/* Resolve the finisher's virtual attachments from the rendered victim pose. */
#include "runtime.h"
#include <math.h>
#include <string.h>

typedef float BoneMatrix[3][4];
typedef void *(__cdecl *SpawnParticle)(const char *, const float *, const float *, void *,
                                          int, int, float, float, float, float);
typedef const unsigned char *(__attribute__((thiscall)) *StudioHeader)(void *, int);
typedef int (__cdecl *FindBone)(const unsigned char *, const char *);
typedef unsigned char (__attribute__((thiscall)) *SetupBones)(void *, BoneMatrix *, int,
                                                               int, float, void *);
typedef unsigned char (__attribute__((thiscall)) *ReadAttachment)(void *, int, BoneMatrix *);

static SpawnParticle spawn_particle;
static ReadAttachment read_attachment;
static StudioHeader studio_header;
static FindBone find_bone;
static unsigned char **client_globals;

enum { VIRTUAL_WOUND = 0x50464900, MAX_BONES = 350 };
static const struct {
    const char *particle;
    float offset[3];
} wounds[] = {
    { "pfi_stealth_mm", {  0.821963f, 4.100571f, -1.339576f } },
    { "pfi_stealth_mf", { -3.247674f, 2.550839f, -0.677471f } },
    { "pfi_stealth_fm", { -3.420155f, 2.990449f, -0.411340f } },
    { "pfi_stealth_ff", { -3.126526f, 2.555326f, -0.387202f } },
};

static int spine_bone(void *actor)
{
    const unsigned char *studio = studio_header(actor, -1);
    if (!studio || memcmp(studio, "IDST", 4) != 0)
        return -1;
    int count;
    memcpy(&count, studio + 0xf0, sizeof(count));
    if (count < 1 || count > MAX_BONES)
        return -1;
    int bone = find_bone(studio, "Bip01 Spine2");
    return bone >= 0 && bone < count ? bone : -1;
}

static unsigned char make_wound_matrix(const BoneMatrix *bone, unsigned index,
                                       BoneMatrix *attachment)
{
    BoneMatrix marker = {0};
    const float *offset = wounds[index].offset;
    for (unsigned row = 0; row < 3; ++row) {
        const float *m = (*bone)[row];
        float axis_length = m[0] * m[0] + m[1] * m[1] + m[2] * m[2];
        if (!(axis_length > 0.01f && axis_length < 100.f))
            return 0;
        float point = m[0] * offset[0] + m[1] * offset[1] + m[2] * offset[2] + m[3];
        if (!isfinite(point))
            return 0;
        marker[row][3] = point;
    }
    /* A zero orientation selects the same world-space flight as the 1.4 markers. */
    memcpy(attachment, marker, sizeof(marker));
    return 1;
}

static unsigned char __cdecl wound_attachment(void *actor, int slot, BoneMatrix *out,
                                               const BoneMatrix *pose)
{
    unsigned index = (unsigned)slot - VIRTUAL_WOUND;
    if (index >= sizeof(wounds) / sizeof(wounds[0]))
        return read_attachment(actor, slot, out);
    int bone = spine_bone(actor);
    return bone >= 0 && make_wound_matrix(pose + bone, index, out);
}

/* Both guarded call sites have the same B0540 frame and SetupBones output.
   Their original thiscall inputs and 8-byte stack cleanup are preserved. */
__attribute__((naked)) static void attachment_bridge(void)
{
    __asm__ volatile(
        "leal 0x380(%%esp), %%eax\n\t"
        "pushl %%eax\n\t"
        "pushl 12(%%esp)\n\t"
        "pushl 12(%%esp)\n\t"
        "pushl %%ecx\n\t"
        "calll %c0\n\t"
        "addl $16, %%esp\n\t"
        "retl $8\n\t"
        : : "i"(wound_attachment) : "memory");
}

static void *__cdecl spawn_wound(const char *name, const float *position, const float *angles,
                                 void *actor, int type, int bone, float a, float b, float c, float d)
{
    if (actor && type == 2 && name && strncmp(name, "pfi_stealth_", 12) == 0) {
        for (unsigned i = 0; i < sizeof(wounds) / sizeof(wounds[0]); ++i) {
            if (strcmp(name, wounds[i].particle) != 0)
                continue;
            int spine = spine_bone(actor);
            if (spine < 0 || spine != bone || !*client_globals)
                return NULL; /* The separate stock Claws event still plays. */
            float time;
            memcpy(&time, *client_globals + 0xc, sizeof(time));
            unsigned char *renderable = (unsigned char *)actor + 4;
            SetupBones setup = (SetupBones)(*(void ***)renderable)[0x3c / sizeof(void *)];
            BoneMatrix pose[MAX_BONES], marker;
            memset(pose[spine], 0, sizeof(pose[spine]));
            if (!setup(renderable, pose, MAX_BONES, 0xfffc, time, NULL) ||
                !make_wound_matrix(pose + spine, i, &marker))
                return NULL;
            float origin[3] = {marker[0][3], marker[1][3], marker[2][3]};
            static const float no_angles[3] = {0};
            return spawn_particle(name, origin, no_angles, actor, 6, VIRTUAL_WOUND + i, a, b, c, d);
        }
    }
    return spawn_particle(name, position, angles, actor, type, bone, a, b, c, d);
}

void pfi_stealth_wound_client(void)
{
    unsigned char *client = (void *)GetModuleHandleA("client.dll");
    if (!client)
        return;
    const IMAGE_DOS_HEADER *dos = (const IMAGE_DOS_HEADER *)client;
    if (dos->e_magic != IMAGE_DOS_SIGNATURE || dos->e_lfanew <= 0 || dos->e_lfanew > 0x1000)
        return;
    const IMAGE_NT_HEADERS32 *pe = (const IMAGE_NT_HEADERS32 *)(client + dos->e_lfanew);
    if (pe->Signature != IMAGE_NT_SIGNATURE || pe->FileHeader.Machine != IMAGE_FILE_MACHINE_I386 ||
        pe->FileHeader.TimeDateStamp != 0x41afaf63 || pe->OptionalHeader.SizeOfImage != 0x6e9000)
        return;

    /* Confirm the dispatcher, both attachment calls and the shared pose buffer ABI. */
    static const unsigned char spawn_site[] =
        "\x56\x8d\x54\x24\x3c\x51\x52\x50\xe8\xd1\x0b\x02\x00\x83\xc4\x28";
    static const unsigned char first_site[] =
        "\x8b\x95\x24\x04\x00\x00\x8d\x4c\x24\x78\x51\x8b\x4c\x24\x14\x52"
        "\xe8\xd3\x0a\xfe\xff\x84\xc0";
    static const unsigned char update_site[] =
        "\x8b\x16\x8b\x4c\x24\x10\x8d\x6e\x34\x55\x52\xe8\x9c\x07\xfe\xff";
    static const unsigned char pose_site[] =
        "\x8d\x84\x24\x78\x03\x00\x00\x51\x68\xfc\xff\x00\x00"
        "\x68\x5e\x01\x00\x00\x50\x8b\xce\xff\x52\x3c";
    if (memcmp(client + 0x93bd2, spawn_site, sizeof(spawn_site) - 1) ||
        memcmp(client + 0xb0e28, first_site, sizeof(first_site) - 1) ||
        memcmp(client + 0xb1164, update_site, sizeof(update_site) - 1) ||
        memcmp(client + 0xb05d3, pose_site, sizeof(pose_site) - 1) ||
        memcmp(client + 0x91910, "\x56\x8b\x74\x24\x08\x57\x83\xfe\x01", 9))
        return;

    spawn_particle = (SpawnParticle)(client + 0xb47b0);
    read_attachment = (ReadAttachment)(client + 0x91910);
    studio_header = (StudioHeader)(client + 0x8f900);
    find_bone = (FindBone)(client + 0x8cdc0);
    client_globals = (unsigned char **)(client + 0x2b8494);

    const unsigned sites[] = {0x93bda, 0xb0e38, 0xb116f};
    const void *targets[] = {spawn_wound, attachment_bridge, attachment_bridge};
    PfiPatch patches[3] = {0};
    for (unsigned i = 0; i < 3; ++i) {
        PfiPatch *patch = patches + i;
        patch->site = client + sites[i] + 1;
        patch->size = sizeof(uint32_t);
        uint32_t delta = (uint32_t)((uintptr_t)targets[i] - (uintptr_t)patch->site - patch->size);
        memcpy(patch->before, patch->site, patch->size);
        memcpy(patch->after, &delta, patch->size);
    }
    pfi_commit(patches, 3);
}
