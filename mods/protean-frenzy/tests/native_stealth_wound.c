/* Exercise the finisher route, native forwarding and rotated bone poses. */
#include <stdio.h>
#include "../native/stealth_wound.c"

static unsigned char studio[0xf4], globals[0x10], *globals_pointer = globals;
static BoneMatrix pose;
static int bone_available = 1, pose_available = 1;
static unsigned spawns, attachments;
static int observed_type, observed_slot;
static float observed_position[3], observed_angles[3];

static void require(int ok, const char *name)
{
    if (!ok) {
        fprintf(stderr, "Failed: %s\n", name);
        ExitProcess(1);
    }
}

static const unsigned char *__attribute__((thiscall)) get_studio(void *actor, int model)
{
    require(actor && model == -1, "rendered actor body");
    return studio;
}

static int __cdecl lookup(const unsigned char *header, const char *name)
{
    require(header == studio && strcmp(name, "Bip01 Spine2") == 0, "exact spine name");
    return bone_available ? 3 : -1;
}

static unsigned char __attribute__((thiscall)) setup_bones(void *renderable, BoneMatrix *out,
                                                          int count, int mask, float time, void *origin)
{
    require(renderable && count == MAX_BONES && mask == 0xfffc && time == 42.f && !origin,
            "native pose request");
    memcpy(out[3], pose, sizeof(pose));
    return pose_available;
}

static unsigned char __attribute__((thiscall)) native_attachment(void *actor, int slot, BoneMatrix *out)
{
    require(actor && slot == 5 && out, "forwarded native attachment");
    ++attachments;
    return 1;
}

static void *__cdecl native_spawn(const char *name, const float *position, const float *angles,
                                   void *actor, int type, int slot, float a, float b, float c, float d)
{
    require(name && actor && a == 1.f && b == 2.f && c == 3.f && d == 4.f, "forwarded spawn arguments");
    ++spawns;
    observed_type = type;
    observed_slot = slot;
    memcpy(observed_position, position, sizeof(observed_position));
    memcpy(observed_angles, angles, sizeof(observed_angles));
    return actor;
}

int pfi_commit(PfiPatch *patches, unsigned count)
{
    (void)patches;
    (void)count;
    return 0;
}

int main(void)
{
    memcpy(studio, "IDST", 4);
    int bone_count = 4;
    memcpy(studio + 0xf0, &bone_count, sizeof(bone_count));
    float time = 42.f;
    memcpy(globals + 0xc, &time, sizeof(time));
    client_globals = &globals_pointer;
    studio_header = get_studio;
    find_bone = lookup;
    spawn_particle = native_spawn;
    read_attachment = native_attachment;

    void *render_vtable[0x3c / sizeof(void *) + 1] = {0};
    render_vtable[0x3c / sizeof(void *)] = setup_bones;
    void *actor[] = {NULL, render_vtable};
    const float origin[] = {21.f, -53.f, 71.f};
    const float angles[] = {4.f, 6.f, 8.f};
    const float pitch[] = {-.523598776f, 0.f, .610865238f};
    const float anchors[][3] = {
        { .821963f, 4.100571f, -1.339576f }, { -3.247674f, 2.550839f, -.677471f },
        { -3.420155f, 2.990449f, -.411340f }, { -3.126526f, 2.555326f, -.387202f }
    };
    BoneMatrix matrices[4], marker;

    for (unsigned pair = 0; pair < 4; ++pair) {
        for (unsigned yaw = 0; yaw < 12; ++yaw) {
            const float angle = yaw * .523598776f;
            const float cy = cosf(angle), sy = sinf(angle);
            for (unsigned tilt = 0; tilt < sizeof(pitch) / sizeof(*pitch); ++tilt) {
                const float cp = cosf(pitch[tilt]), sp = sinf(pitch[tilt]);
                BoneMatrix rotation = {
                    {cy * cp, -sy, cy * sp, origin[0]},
                    {sy * cp,  cy, sy * sp, origin[1]},
                    {-sp,     0.f, cp,      origin[2]}
                };
                memcpy(pose, rotation, sizeof(pose));
                memcpy(matrices[3], rotation, sizeof(pose));
                require(spawn_wound(wounds[pair].particle, origin, angles, actor, 2, 3,
                                    1.f, 2.f, 3.f, 4.f) == actor, "success victim event");
                require(observed_type == 6 && observed_slot == VIRTUAL_WOUND + (int)pair, "virtual attachment route");
                require(wound_attachment(actor, observed_slot, &marker, matrices), "live pose attachment");
                for (unsigned row = 0; row < 3; ++row) {
                    double expected = origin[row];
                    for (unsigned col = 0; col < 3; ++col) {
                        expected += (double)rotation[row][col] * anchors[pair][col];
                        require(marker[row][col] == 0.f, "world-space particle axes");
                    }
                    require(observed_angles[row] == 0.f, "neutral seed angles");
                    require(fabs(marker[row][3] - expected) < .0001 &&
                            fabs(observed_position[row] - expected) < .0001, "rotated wound position");
                }
            }
        }
    }

    require(spawns == 144, "all wound routes tested");
    require(wound_attachment(actor, 5, &marker, matrices) && attachments == 1, "native attachments unaffected");
    require(spawn_wound("pfi_claws_stock", origin, angles, actor, 2, 3, 1, 2, 3, 4) == actor &&
            observed_type == 2 && observed_slot == 3 && !memcmp(observed_position, origin, sizeof(origin)),
            "ordinary Claws burst forwarded");
    require(spawn_wound("pfi_stealth_fm", origin, angles, actor, 6, 5, 1, 2, 3, 4) == actor &&
            observed_type == 6 && observed_slot == 5, "1.4 events forwarded");
    require(!spawn_wound("pfi_stealth_fm", origin, angles, actor, 2, 4, 1, 2, 3, 4), "wrong bone skipped");
    bone_available = 0;
    require(!spawn_wound("pfi_stealth_fm", origin, angles, actor, 2, 3, 1, 2, 3, 4), "unsupported skeleton skipped");
    require(!wound_attachment(actor, VIRTUAL_WOUND, &marker, matrices), "missing bone during update");
    bone_available = 1;
    pose_available = 0;
    require(!spawn_wound("pfi_stealth_fm", origin, angles, actor, 2, 3, 1, 2, 3, 4), "missing pose skipped");
    require(spawns == 146, "invalid custom events did not spawn");
    puts("PASS: 144 rotated wound routes, stock burst, 1.4 forwarding, missing bones and poses");
    return 0;
}
