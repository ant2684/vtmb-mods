/* Test-only root dispatch and child-definition lookup tracing. */
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

typedef void *(__cdecl *Spawn)(const char *, void *, void *, void *, int, int,
                               float, float, float, float);
static Spawn native_spawn;
static void *child_success, *child_failure;
#ifdef PFI_RUNTIME_PARTICLES
static void *position_actor,*position_effect;
static struct { void *def; char name[64]; } definitions[8];
static unsigned definition_count;
static struct { void *particle; void *def; unsigned updates; } observed[32];
static unsigned observed_count;
typedef void *(__attribute__((thiscall)) *Birth)(void *,void *,void *,int,void *);
typedef void (__attribute__((thiscall)) *Update)(void *,void *,float,int,void *);
static Birth native_birth;
static Update native_update;
static const char *definition_name(void *def) {
    for (unsigned i=0;i<definition_count;i++) if (definitions[i].def==def) return definitions[i].name;
    return NULL;
}
static void remember_definition(const char *name,void *def) {
    if (!def || (strcmp(name,"pfi_wound_blood") && strncmp(name,"pfi_wound_blood_",16)) || definition_name(def) || definition_count==8) return;
    definitions[definition_count].def=def;
    strncpy(definitions[definition_count].name,name,63);definition_count++;
}
#define FIELD(p,o) (*(float *)((unsigned char *)(p)+(o)))
#define UINTFIELD(p,o) (*(uint32_t *)((unsigned char *)(p)+(o)))
static void log_vectors(FILE *f,void *p) {
    fprintf(f,",\"base\":[%.8g,%.8g,%.8g],\"offset\":[%.8g,%.8g,%.8g],\"position\":[%.8g,%.8g,%.8g],\"basis_x\":[%.8g,%.8g,%.8g],\"basis_y\":[%.8g,%.8g,%.8g]",
      FIELD(p,0x48),FIELD(p,0x4c),FIELD(p,0x50),FIELD(p,0x54),FIELD(p,0x58),FIELD(p,0x5c),
      FIELD(p,0x6c),FIELD(p,0x70),FIELD(p,0x74),FIELD(p,0x84),FIELD(p,0x88),FIELD(p,0x8c),FIELD(p,0x90),FIELD(p,0x94),FIELD(p,0x98));
}
__declspec(dllexport) void *__attribute__((thiscall)) probe_birth(void *self,void *def,void *parent,int index,void *pos) {
    void *p=native_birth(self,def,parent,index,pos);
    const char *name=definition_name(def);
    if (!p || !name || !parent || index<0 || index>=16 || observed_count==32) return p;
    unsigned char *vars=*(unsigned char **)((unsigned char *)parent+0x1a4);
    if (!vars) return p;
    vars+=index*0x180+4;
    observed[observed_count].particle=p;observed[observed_count].def=def;observed_count++;
    FILE *f=fopen("pfi_runtime_particles.jsonl","a");
    if (f) {
      fprintf(f,"{\"kind\":\"birth\",\"particle\":\"%p\",\"name\":\"%s\",\"flags\":%u,\"theta\":%.8g,\"phi\":%.8g,\"radius\":%.8g,\"phi_range\":[%.8g,%.8g],\"z_range\":[%.8g,%.8g],\"radius_range\":[%.8g,%.8g]",
        p,name,UINTFIELD(p,0x24),FIELD(p,0x64),FIELD(p,0x68),FIELD(p,0x60),FIELD(vars,0xf0),FIELD(vars,0xf4),FIELD(vars,0x12c),FIELD(vars,0x130),FIELD(vars,0xc8),FIELD(vars,0xcc));
      log_vectors(f,p);
      if (position_actor && position_effect) {
        unsigned char *actor=position_actor,*effect=position_effect;
        unsigned char *studio=*(void **)(actor+0x6ac);
        unsigned char *cache=*(void **)(effect+0x470);
        fprintf(f,",\"attachment_count\":%d,\"requested_bone\":%d",*(int *)(effect+0x47c),*(int *)(effect+0x424));
        if (studio && !memcmp(studio,"IDST",4)) {
          fputs(",\"actor_studio\":\"",f);
          for (unsigned j=0;j<128 && studio[12+j];j++) {
            unsigned char c=studio[12+j];if(c=='\\'||c=='\"')fputc('\\',f);
            if(c>=32 && c<127)fputc(c,f);
          }
          fputc('\"',f);
        }
        if (cache && *(int *)(effect+0x47c)>0) {
          fprintf(f,",\"cache_bone\":%d,\"cache_box\":%d,\"cache_axis\":%d,\"cache_position\":[%.8g,%.8g,%.8g],\"cache_angles\":[%.8g,%.8g,%.8g]",
            *(int *)cache,*(int *)(cache+4),*(int *)(cache+8),FIELD(cache,0x10),FIELD(cache,0x14),FIELD(cache,0x18),FIELD(cache,0x34),FIELD(cache,0x38),FIELD(cache,0x3c));
        }
      }
      fputs("}\n",f);fclose(f);
    }
    return p;
}
__declspec(dllexport) void __attribute__((thiscall)) probe_update(void *self,void *p,float dt,int mode,void *delta) {
    native_update(self,p,dt,mode,delta);
    for (unsigned i=0;i<observed_count;i++) {
      if (observed[i].particle!=p || observed[i].def!=*(void **)((unsigned char *)p+4) || observed[i].updates>=12) continue;
      observed[i].updates++;
      FILE *f=fopen("pfi_runtime_particles.jsonl","a");
      if (f) {
        fprintf(f,"{\"kind\":\"update\",\"particle\":\"%p\",\"age\":%.8g,\"flags\":%u,\"theta\":%.8g,\"phi\":%.8g,\"radius\":%.8g,\"radial_speed\":%.8g,\"elevation_speed\":%.8g,\"dt\":%.8g",
          p,FIELD(p,0x1c),UINTFIELD(p,0x24),FIELD(p,0x64),FIELD(p,0x68),FIELD(p,0x60),FIELD(p,0x114),FIELD(p,0x15c),dt);
        log_vectors(f,p);
      if (position_actor && position_effect) {
        unsigned char *actor=position_actor,*effect=position_effect;
        unsigned char *studio=*(void **)(actor+0x6ac);
        unsigned char *cache=*(void **)(effect+0x470);
        fprintf(f,",\"attachment_count\":%d,\"requested_bone\":%d",*(int *)(effect+0x47c),*(int *)(effect+0x424));
        if (studio && !memcmp(studio,"IDST",4)) {
          fputs(",\"actor_studio\":\"",f);
          for (unsigned j=0;j<128 && studio[12+j];j++) {
            unsigned char c=studio[12+j];if(c=='\\'||c=='\"')fputc('\\',f);
            if(c>=32 && c<127)fputc(c,f);
          }
          fputc('\"',f);
        }
        if (cache && *(int *)(effect+0x47c)>0) {
          fprintf(f,",\"cache_bone\":%d,\"cache_box\":%d,\"cache_axis\":%d,\"cache_position\":[%.8g,%.8g,%.8g],\"cache_angles\":[%.8g,%.8g,%.8g]",
            *(int *)cache,*(int *)(cache+4),*(int *)(cache+8),FIELD(cache,0x10),FIELD(cache,0x14),FIELD(cache,0x18),FIELD(cache,0x34),FIELD(cache,0x38),FIELD(cache,0x3c));
        }
      }
      fputs("}\n",f);fclose(f);
      }
      break;
    }
}
static int guarded_call(unsigned char *site,unsigned char *target) {
    int32_t d;memcpy(&d,site+1,4);return site[0]==0xe8 && site+5+d==target;
}
static void replace_call(unsigned char *site,void *target) {
    DWORD old,tmp;if (!VirtualProtect(site+1,4,PAGE_EXECUTE_READWRITE,&old)) return;
    int32_t d=(int32_t)((uintptr_t)target-(uintptr_t)(site+5));memcpy(site+1,&d,4);
    FlushInstructionCache(GetCurrentProcess(),site,5);VirtualProtect(site+1,4,old,&tmp);
}
#endif


static void __cdecl trace_child(const char *name, void *definition)
{
    if (!name || strncmp(name, "pfi_", 4))
        return;
#ifdef PFI_RUNTIME_PARTICLES
    remember_definition(name,definition);
#endif
    FILE *log = fopen("pfi_child_trace.log", "a");
    if (log) {
        fprintf(log, "%s %d\n", name, definition != NULL);
        fclose(log);
    }
}

__attribute__((naked)) static void child_bridge(void)
{
    __asm__ volatile(
        "pushfl\n\t"
        "pushal\n\t"
        "subl $528, %%esp\n\t"
        "leal 15(%%esp), %%eax\n\t"
        "andl $-16, %%eax\n\t"
        "fxsave (%%eax)\n\t"
        /* Saved EAX and ESI from pushal, above the FXSAVE space. */
        "movl 556(%%esp), %%eax\n\t"
        "movl 532(%%esp), %%edx\n\t"
        "pushl %%eax\n\t"
        "pushl %%edx\n\t"
        "calll %c0\n\t"
        "addl $8, %%esp\n\t"
        "leal 15(%%esp), %%eax\n\t"
        "andl $-16, %%eax\n\t"
        "fxrstor (%%eax)\n\t"
        "addl $528, %%esp\n\t"
        "popal\n\t"
        "popfl\n\t"
        /* Reproduce the displaced test, store and conditional branch. */
        "testl %%eax, %%eax\n\t"
        "movl %%eax, 24(%%esp)\n\t"
        "jz 1f\n\t"
        "jmp *%1\n\t"
        "1: jmp *%2\n\t"
        : : "i"(trace_child), "m"(child_success), "m"(child_failure) : "memory");
}

static void *__cdecl trace_spawn(const char *name, void *position, void *angles,
                                 void *actor, int type, int bone,
                                 float a, float b, float c, float d)
{
    void *particle = native_spawn(name, position, angles, actor, type, bone, a, b, c, d);
#ifdef PFI_RUNTIME_PARTICLES
    if (name && !strncmp(name,"pfi_stealth_",12) && particle && actor) {
        position_actor=actor;position_effect=particle;
    }
#endif
    if (name && (!strncmp(name, "pfi_stealth_", 12) ||
                 !strcmp(name, "stealth_claws_emitter"))) {
        FILE *log = fopen("pfi_stealth_trace.log", "a");
        if (log) {
            fprintf(log, "%s %d %d %d\n", name, type, bone, particle != NULL);
            fclose(log);
        }
    }
    return particle;
}

__declspec(dllexport) void loaded_client(void)
{
    unsigned char *base = (void *)GetModuleHandleA("client.dll");
    unsigned char *engine = (void *)GetModuleHandleA("engine.dll");
    if (!base || !engine || child_success)
        return;
#ifndef PFI_WOUND_BIRTH_ONLY
    unsigned char *site = base + 0x93bda;
#endif
    unsigned char *child = engine + 0xc8f78;
    static const unsigned char child_before[] = {0x85,0xc0,0x89,0x44,0x24,0x18,0x75,0x14};
#ifndef PFI_WOUND_BIRTH_ONLY
    int32_t original;
    memcpy(&original, site + 1, sizeof(original));
    if (site[0] != 0xe8 || site + 5 + original != base + 0xb47b0)
        return;
#endif
    if (memcmp(child, child_before, sizeof(child_before)))
        return;
#ifdef PFI_RUNTIME_PARTICLES
    if (!guarded_call(engine+0xcdac5,engine+0xcde50) ||
        !guarded_call(engine+0xcdb68,engine+0xcc960) ||
        !guarded_call(engine+0xcd8b3,engine+0xcc960)) return;
#endif
    DWORD prior, discarded;
    if (!VirtualProtect(child, 8, PAGE_EXECUTE_READWRITE, &prior))
        return;
    child_success = engine + 0xc8f94;
    child_failure = engine + 0xc8f80;
    int32_t delta = (int32_t)((uintptr_t)child_bridge - (uintptr_t)(child + 5));
    child[0] = 0xe9;
    memcpy(child + 1, &delta, 4);
    memset(child + 5, 0x90, 3);
    FlushInstructionCache(GetCurrentProcess(), child, 8);
    VirtualProtect(child, 8, prior, &discarded);

#ifndef PFI_WOUND_BIRTH_ONLY
    if (!VirtualProtect(site + 1, 4, PAGE_EXECUTE_READWRITE, &prior))
        return;
    native_spawn = (Spawn)(site + 5 + original);
    delta = (int32_t)((uintptr_t)trace_spawn - (uintptr_t)(site + 5));
    memcpy(site + 1, &delta, 4);
    FlushInstructionCache(GetCurrentProcess(), site, 5);
    VirtualProtect(site + 1, 4, prior, &discarded);
#endif
#ifdef PFI_RUNTIME_PARTICLES
    native_birth=(Birth)(engine+0xcde50);native_update=(Update)(engine+0xcc960);
    replace_call(engine+0xcdac5,(void *)probe_birth);
    replace_call(engine+0xcdb68,(void *)probe_update);
    replace_call(engine+0xcd8b3,(void *)probe_update);
#endif
}

BOOL WINAPI DllMain(HINSTANCE instance, DWORD reason, LPVOID reserved)
{
    (void)instance; (void)reason; (void)reserved;
    return TRUE;
}
