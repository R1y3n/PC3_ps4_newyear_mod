/*
 * pc3_newyear - Project CARS 3 (CUSA16105) Happy New Year show, no PC needed.
 *
 * Hold for 1 second (works in the pause menu):
 *   L3 + R3        arm for real midnight
 *   L3 + SQUARE    rehearsal, "midnight" in 90 s
 *   L3 + TRIANGLE  disarm: stop and restore the game
 *
 * While armed the plugin holds R3 (rear view) for you, and your own car follows
 * the same revs, lights and steering as the bots (so it is held in place too).
 *
 * Midnight is 1 January 00:00 in the console's own time zone setting.
 *
 * Every step is shown as a notification and written to klog as "[pc3ny] ...".
 */
#include <Common.h>
#include <GoldHEN.h>
#include <stdint.h>
#include <string.h>
#include <time.h>

#include <orbis/Sysmodule.h>
#include <orbis/UserService.h>
#include <orbis/SystemService.h>
#include <orbis/Pad.h>

#include "plugin_common.h"

attr_public const char *g_pluginName = "pc3_newyear";
attr_public const char *g_pluginDesc = "Project CARS 3 New Year show";
attr_public const char *g_pluginAuth = "Joe";
attr_public u32 g_pluginVersion = 0x00000100;

/* ---- game addresses (offsets from the eboot base) ------------------------ */
#define OFF_BOTS_FN    0xE90960u   /* per-car state update          */
#define OFF_LAMPS_FN   0xE96680u   /* per-car function, every frame */
#define OFF_SETTER     0xF17C90u   /* headlight setter              */
#define OFF_BOTS_CAVE  0x23C7500u
#define OFF_LAMPS_CAVE 0x23C7700u
#define OFF_VARS       0x23C7300u
#define OFF_CARTABLE   0x2A86868u

/* variables read by the injected code */
#define V_HOLD   (OFF_VARS + 0x00)  /* float, -1 = bots released          */
#define V_LAMPS  (OFF_VARS + 0x04)  /* u32, 1 = we drive the headlights   */
#define V_MASK   (OFF_VARS + 0x08)  /* u32, bit n = headlights of car n   */
#define V_REVS   (OFF_VARS + 0x10)  /* 4 floats, revs for car number % 4  */
#define V_STEER  (OFF_VARS + 0x20)  /* float, -1..1                       */

static const uint8_t BOTS_SIG[]   = { 0x55, 0x48, 0x89, 0xe5, 0x41, 0x57, 0x41, 0x56, 0x41, 0x55, 0x41, 0x54, 0x53, 0x48 };
static const uint8_t LAMPS_SIG[]  = { 0x55, 0x48, 0x89, 0xe5, 0x41, 0x57, 0x41, 0x56, 0x41, 0x55, 0x41, 0x54, 0x53, 0x48, 0x83, 0xe4 };
static const uint8_t SETTER_SIG[] = { 0x55, 0x48, 0x89, 0xe5, 0x41, 0x56, 0x53, 0x48, 0x83, 0xec, 0x40, 0x4c, 0x8b, 0x35, 0x1e, 0xa1 };

/* position independent: every reference inside is rip-relative */
static const uint8_t BOTS_CODE[] = {
    0x83, 0xbf, 0x64, 0x24, 0x00, 0x00, 0x02, 0x0f, 0x85, 0xc8, 0x00, 0x00,
    0x00, 0x8b, 0x05, 0xed, 0xfd, 0xff, 0xff, 0x85, 0xc0, 0x0f, 0x88, 0xba,
    0x00, 0x00, 0x00, 0x8b, 0x8f, 0x10, 0x16, 0x00, 0x00, 0x83, 0xe1, 0x03,
    0x48, 0x8d, 0x05, 0xe5, 0xfd, 0xff, 0xff, 0xc5, 0xfa, 0x10, 0x04, 0x88,
    0xc5, 0xfa, 0x59, 0x87, 0x7c, 0x0a, 0x00, 0x00, 0xc5, 0xfa, 0x11, 0x87,
    0xd4, 0x01, 0x00, 0x00, 0xc5, 0xfa, 0x11, 0x87, 0x24, 0x18, 0x00, 0x00,
    0x8b, 0x05, 0xd2, 0xfd, 0xff, 0xff, 0x89, 0x87, 0xc8, 0x01, 0x00, 0x00,
    0x89, 0x87, 0x18, 0x18, 0x00, 0x00, 0xc5, 0xf9, 0x6e, 0xc8, 0xc5, 0xf2,
    0x59, 0x0d, 0x7e, 0x00, 0x00, 0x00, 0xc5, 0xfa, 0x11, 0x8f, 0xe4, 0x01,
    0x00, 0x00, 0xc5, 0xfa, 0x11, 0x8f, 0x34, 0x18, 0x00, 0x00, 0xc5, 0xfa,
    0x59, 0x05, 0x62, 0x00, 0x00, 0x00, 0xc5, 0xfa, 0x11, 0x87, 0xd4, 0x11,
    0x00, 0x00, 0xc5, 0xfa, 0x11, 0x87, 0xf8, 0x11, 0x00, 0x00, 0xc6, 0x87,
    0xd0, 0x01, 0x00, 0x00, 0x00, 0xc7, 0x87, 0xac, 0x01, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x00, 0xc7, 0x87, 0xb0, 0x01, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x00, 0xc7, 0x87, 0xb4, 0x01, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0xc7,
    0x87, 0x10, 0x0a, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0xb8, 0x00, 0x00,
    0x80, 0x3f, 0x89, 0x87, 0xe8, 0x01, 0x00, 0x00, 0x89, 0x87, 0x00, 0x12,
    0x00, 0x00, 0x89, 0x87, 0x38, 0x18, 0x00, 0x00, 0xc3, 0x55, 0x48, 0x89,
    0xe5, 0x41, 0x57, 0xe9, 0x86, 0x93, 0xac, 0xfe, 0x50, 0x77, 0xd6, 0x3d,
    0x7b, 0x14, 0xae, 0x3e,
};
static const uint8_t LAMPS_CODE[] = {
    0x83, 0x3d, 0xfd, 0xfb, 0xff, 0xff, 0x00, 0x0f, 0x84, 0x8c, 0x00, 0x00,
    0x00, 0x57, 0x56, 0x52, 0x51, 0x41, 0x50, 0x41, 0x51, 0x48, 0x83, 0xec,
    0x28, 0xc5, 0xf8, 0x11, 0x04, 0x24, 0xc5, 0xf8, 0x11, 0x4c, 0x24, 0x10,
    0x48, 0x8d, 0xbe, 0x20, 0xd5, 0xff, 0xff, 0x8b, 0x8f, 0x10, 0x16, 0x00,
    0x00, 0x8b, 0x05, 0xd1, 0xfb, 0xff, 0xff, 0x0f, 0xa3, 0xc8, 0xb8, 0x00,
    0x00, 0x00, 0x00, 0x0f, 0x83, 0x05, 0x00, 0x00, 0x00, 0xb8, 0x00, 0x00,
    0x80, 0x3f, 0x39, 0x87, 0x98, 0x11, 0x00, 0x00, 0x0f, 0x84, 0x2c, 0x00,
    0x00, 0x00, 0x85, 0xc0, 0x0f, 0x84, 0x10, 0x00, 0x00, 0x00, 0xf0, 0x81,
    0x8f, 0x90, 0x11, 0x00, 0x00, 0x00, 0x00, 0x10, 0x00, 0xe9, 0x0b, 0x00,
    0x00, 0x00, 0xf0, 0x81, 0xa7, 0x90, 0x11, 0x00, 0x00, 0xff, 0xff, 0xef,
    0xff, 0xc5, 0xf9, 0x6e, 0xc0, 0xe8, 0x0e, 0x05, 0xb5, 0xfe, 0xc5, 0xf8,
    0x10, 0x04, 0x24, 0xc5, 0xf8, 0x10, 0x4c, 0x24, 0x10, 0x48, 0x83, 0xc4,
    0x28, 0x41, 0x59, 0x41, 0x58, 0x59, 0x5a, 0x5e, 0x5f, 0x55, 0x48, 0x89,
    0xe5, 0x41, 0x57, 0xe9, 0xe2, 0xee, 0xac, 0xfe,
};

/* ---- show settings ------------------------------------------------------- */
#define IDLE      0.13f     /* fraction of the rev limit */
#define FULL      0.985f
#define BUILD_UP  60.0      /* seconds of revving before midnight */
#define ALL       0xFFFFFFFFu
#define INCLUDE_MY_CAR 1    /* 0 = only the bots are held and revved */
#define MAX_RATE  15.0f     /* headlight changes per second at full speed; raise or lower here */
#define LOG(fmt, ...) final_printf("[pc3ny] " fmt "\n", ##__VA_ARGS__)

/* sine of (cycles * 2 pi), without the math library */
static float wave(float cycles)
{
    float x = cycles - (float)(int)cycles;
    if (x < 0) x += 1.0f;
    float sign = 1.0f;
    if (x >= 0.5f) { x -= 0.5f; sign = -1.0f; }
    float t = x * 2.0f, q = t * (1.0f - t);
    return sign * 16.0f * q / (5.0f - 4.0f * q);
}

static volatile int g_running = 1;
static OrbisPthread g_thread;
static int g_thread_ok = 0;
static uintptr_t g_base = 0;
static char g_title[16] = {0};
static int g_installed = 0;

static volatile int g_hold_r3 = 0;
/* ---- memory -------------------------------------------------------------- */
static int unlock(uint32_t off, size_t len)
{
    uintptr_t from = (g_base + off) & ~(uintptr_t)0x3FFF;
    uintptr_t to = (g_base + off + len + 0x3FFF) & ~(uintptr_t)0x3FFF;
    return sceKernelMprotect((void *)from, to - from, 7);
}

static void set_f(uint32_t off, float v)    { *(volatile float *)(g_base + off) = v; }
static void set_u(uint32_t off, uint32_t v) { *(volatile uint32_t *)(g_base + off) = v; }

/* replace the first 6 bytes of a function with one aligned 8-byte store */
static void put6(uint32_t off, const uint8_t six[6])
{
    uint64_t word = *(volatile uint64_t *)(g_base + off);
    memcpy(&word, six, 6);
    __atomic_store_n((uint64_t *)(g_base + off), word, __ATOMIC_SEQ_CST);
}

static void make_jump(uint32_t from, uint32_t to, uint8_t out[6])
{
    int32_t rel = (int32_t)(to - (from + 5));
    out[0] = 0xE9;
    memcpy(out + 1, &rel, 4);
    out[5] = 0x90;
}

/* ---- rear view: hold R3 in what the game reads from the pad --------------
 * No code is hooked. The game calls the pad library through pointers in its
 * import table; we point three of them at the functions below and call the
 * originals from there. Our own thread uses the plugin's imports, so it still
 * sees the real buttons.
 */
typedef int32_t (*read_many_fn)(int32_t, void *, int32_t);
typedef int32_t (*read_one_fn)(int32_t, void *);

static read_many_fn g_read;
static read_one_fn g_read_state, g_read_ext;

static void press_r3(void *data)
{
    if (g_hold_r3)
        *(uint32_t *)data |= ORBIS_PAD_BUTTON_R3;    /* buttons are the first field */
}

static int32_t my_read(int32_t handle, void *data, int32_t num)
{
    int32_t n = g_read(handle, data, num);
    for (int32_t i = 0; i < n; i++)
        press_r3((uint8_t *)data + i * 0x78);        /* one sample is 0x78 bytes */
    return n;
}

static int32_t my_read_state(int32_t handle, void *data)
{
    int32_t ret = g_read_state(handle, data);
    if (ret == 0) press_r3(data);
    return ret;
}

static int32_t my_read_ext(int32_t handle, void *data)
{
    int32_t ret = g_read_ext(handle, data);
    if (ret == 0) press_r3(data);
    return ret;
}

static const struct { uint32_t slot, thunk; } PADS[3] = {
    { 0x24F3198u, 0x1EE1830u },     /* scePadRead         */
    { 0x24F2D18u, 0x1EE0F30u },     /* scePadReadState    */
    { 0x24F3BC0u, 0x1EE2C80u },     /* scePadReadStateExt */
};
static uintptr_t g_pad_orig[3];

static void pads_redirect(void)
{
    uintptr_t mine[3] = { (uintptr_t)my_read, (uintptr_t)my_read_state, (uintptr_t)my_read_ext };

    for (int i = 0; i < 3; i++) {
        const uint8_t *t = (const uint8_t *)(g_base + PADS[i].thunk);
        int32_t rel;
        memcpy(&rel, t + 2, 4);
        uintptr_t *slot = (uintptr_t *)(g_base + PADS[i].slot);
        /* the stub must be "jmp [our slot]" and the slot already filled in */
        if (t[0] != 0xFF || t[1] != 0x25 || PADS[i].thunk + 6 + rel != PADS[i].slot ||
            *slot < 0x10000 || (*slot >= g_base && *slot < g_base + 0x3000000) ||
            *slot == mine[i] || unlock(PADS[i].slot, 8) != 0) {
            LOG("pad %d not redirected (slot 0x%lx)", i, (long)*slot);
            continue;
        }
        g_pad_orig[i] = *slot;
        if (i == 0) g_read = (read_many_fn)*slot;
        if (i == 1) g_read_state = (read_one_fn)*slot;
        if (i == 2) g_read_ext = (read_one_fn)*slot;
        __atomic_store_n(slot, mine[i], __ATOMIC_SEQ_CST);
        LOG("pad %d redirected", i);
    }
}

static void pads_restore(void)
{
    g_hold_r3 = 0;
    for (int i = 0; i < 3; i++) {
        if (!g_pad_orig[i]) continue;
        __atomic_store_n((uintptr_t *)(g_base + PADS[i].slot), g_pad_orig[i], __ATOMIC_SEQ_CST);
        g_pad_orig[i] = 0;
    }
}

static int install(void)
{
    uint8_t jump[6];

    if (memcmp((void *)(g_base + OFF_BOTS_FN), BOTS_SIG, sizeof(BOTS_SIG)) ||
        memcmp((void *)(g_base + OFF_LAMPS_FN), LAMPS_SIG, sizeof(LAMPS_SIG)) ||
        memcmp((void *)(g_base + OFF_SETTER), SETTER_SIG, sizeof(SETTER_SIG)))
        return -1;                      /* other version, or PC patches still on */

    if (unlock(OFF_VARS, 0x800) || unlock(OFF_BOTS_FN, 16) || unlock(OFF_LAMPS_FN, 16))
        return -2;

    set_f(V_HOLD, -1.0f);
    set_u(V_LAMPS, 0);
    memcpy((void *)(g_base + OFF_BOTS_CAVE), BOTS_CODE, sizeof(BOTS_CODE));
    if (INCLUDE_MY_CAR)     /* blank the "is it a bot?" test so every car takes this path */
        memset((void *)(g_base + OFF_BOTS_CAVE), 0x90, 13);
    memcpy((void *)(g_base + OFF_LAMPS_CAVE), LAMPS_CODE, sizeof(LAMPS_CODE));

    make_jump(OFF_BOTS_FN, OFF_BOTS_CAVE, jump);
    put6(OFF_BOTS_FN, jump);
    make_jump(OFF_LAMPS_FN, OFF_LAMPS_CAVE, jump);
    put6(OFF_LAMPS_FN, jump);
    pads_redirect();
    g_installed = 1;
    return 0;
}

static void restore(void)
{
    if (!g_installed) return;
    pads_restore();
    set_f(V_HOLD, -1.0f);
    set_u(V_LAMPS, 0);
    put6(OFF_BOTS_FN, BOTS_SIG);
    put6(OFF_LAMPS_FN, LAMPS_SIG);
    g_installed = 0;
}

static int count_cars(int *bots)
{
    int total = 0;
    *bots = 0;
    for (int i = 0; i < 64; i++) {
        uintptr_t car = *(volatile uintptr_t *)(g_base + OFF_CARTABLE + 8 * i);
        if (!car) continue;
        total++;
        if (*(volatile uint32_t *)(car + 0x2464) == 2) (*bots)++;
    }
    return total;
}

/* ---- time ---------------------------------------------------------------- */
static int64_t days_from_civil(int y, int m, int d)
{
    y -= m <= 2;
    int era = y / 400;
    unsigned yoe = (unsigned)(y - era * 400);
    unsigned doy = (153 * (m > 2 ? m - 3 : m + 9) + 2) / 5 + d - 1;
    unsigned doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    return (int64_t)era * 146097 + doe - 719468;
}

/* seconds from now until 1 January 00:00, console local time */
static double seconds_to_new_year(void)
{
    int32_t zone_min = 0, summer = 0;
    sceSystemServiceParamGetInt(ORBIS_SYSTEM_SERVICE_PARAM_ID_TIME_ZONE, &zone_min);
    sceSystemServiceParamGetInt(5 /* summer time */, &summer);

    struct timespec ts = {0, 0};
    clock_gettime(CLOCK_REALTIME, &ts);
    int64_t local = (int64_t)ts.tv_sec + zone_min * 60 + (summer ? 3600 : 0);
    double fraction = ts.tv_nsec / 1e9;
    LOG("utc %lld zone %d min summer %d", (long long)ts.tv_sec, zone_min, summer);
    int year = 1970;
    while (days_from_civil(year + 1, 1, 1) * 86400 <= local) year++;

    int64_t this_one = days_from_civil(year, 1, 1) * 86400;
    if (local - this_one < 3600)
        return (double)(this_one - local) - fraction;   /* just passed: celebrate now */
    return (double)(days_from_civil(year + 1, 1, 1) * 86400 - local) - fraction;
}

/* ---- the show ------------------------------------------------------------ */
struct show { float rev_phase, light_phase, steer_phase; };

static void frame(struct show *s, double left, float dt,
                  float *revs, uint32_t *mask, float *steer)
{
    *steer = 0.0f;
    *mask = ALL;
    *revs = IDLE;

    if (left > BUILD_UP)
        return;

    if (left > 10.0) {                                  /* build-up */
        float p = 1.0f - (float)(left / BUILD_UP);
        s->rev_phase += dt / (6.0f - 4.8f * p);
        float swing = 0.5f - 0.5f * wave(s->rev_phase + 0.25f);   /* cosine */
        float low = IDLE + 0.35f * p, high = 0.35f + (FULL - 0.35f) * p;
        *revs = low + (high - low) * swing;
        /* all cars together, at most 4 changes a second so every car keeps up */
        s->light_phase += dt * (1.0f + 3.0f * p);
        *mask = ((int)s->light_phase & 1) ? 0 : ALL;
        s->steer_phase += dt * (0.3f + 0.5f * p);
        *steer = (0.2f + 0.5f * p) * wave(s->steer_phase);
    } else if (left > 0.0) {                            /* one hard rev per count */
        int count = (int)left;
        if (left > count) count++;                      /* round up */
        float since = (float)(count - left);
        float peak = 0.65f + (FULL - 0.65f) * (10 - count) / 9.0f;
        *revs = since < 0.45f ? peak : IDLE;
        float p = 1.0f - (float)(left / 10.0);          /* all cars, faster and faster */
        s->light_phase += dt * (4.0f + (MAX_RATE - 4.0f) * p);
        *mask = ((int)s->light_phase & 1) ? 0 : ALL;
        *steer = (count & 1) ? 0.8f : -0.8f;
    } else {                                            /* Happy New Year */
        int fast = -left < 6.0;
        *revs = FULL;
        s->light_phase += dt * MAX_RATE;
        double cycle = -left - 8.0 * (double)(int)(-left / 8.0);
        if (cycle < 6.0) {                              /* 6 s: every car on its own beat */
            uint32_t bits = 0;
            for (int car = 0; car < 32; car++) {
                float own = s->light_phase * (0.55f + 0.09f * (car % 6)) + 0.37f * car;
                if (!((int)own & 1)) bits |= 1u << car;
            }
            *mask = bits;
        } else {                                        /* 2 s: all together */
            *mask = ((int)s->light_phase & 1) ? 0 : ALL;
        }
        s->steer_phase += dt * (fast ? 2.5f : 0.5f);
        *steer = (fast ? 1.0f : 0.5f) * wave(s->steer_phase);
    }
}

/* ---- controller ---------------------------------------------------------- */
static int g_pad_state = -1;     /* 0 = reading the controller */

static uint32_t pad_buttons(void)
{
    OrbisUserServiceLoginUserIdList users;
    uint32_t held = 0;
    int err = sceUserServiceGetLoginUserIdList(&users);
    if (err != 0) { g_pad_state = err; return 0; }
    g_pad_state = 1;                              /* 1 = no open controller found */
    for (int i = 0; i < ORBIS_USER_SERVICE_MAX_LOGIN_USERS; i++) {
        if (users.userId[i] == ORBIS_USER_SERVICE_USER_ID_INVALID) continue;
        int32_t pad = scePadGetHandle(users.userId[i], ORBIS_PAD_PORT_TYPE_STANDARD, 0);
        if (pad < 0) continue;
        OrbisPadData data;
        memset(&data, 0, sizeof(data));
        int got = scePadReadState(pad, &data);
        if (got == 0 && data.connected) { held |= data.buttons; g_pad_state = 0; }
        else g_pad_state = got ? got : 2;         /* 2 = not connected */
    }
    return held;
}

static void *show_thread(void *arg)
{
    (void)arg;
    struct show s;
    int armed = 0, warned = 0, greeted = 0, cars = 0, latch = 0;
    double target = 0;                      /* process time of midnight, seconds */
    uint64_t combo_since = 0, last = sceKernelGetProcessTime(), beat = 0;

    sceKernelUsleep(8000000);               /* let the game and its pad come up */
    pad_buttons();
    Notify(TEX_ICON_SYSTEM, "PC3 New Year ready (%s)\nHold L3+R3 arm, L3+Square test, L3+Triangle stop\nController: %s",
           g_title, g_pad_state == 0 ? "OK" : "not read yet");
    LOG("thread running, title '%s', base 0x%lx, pad state 0x%x", g_title, (long)g_base, g_pad_state);

    while (g_running) {
        sceKernelUsleep(16000);             /* about 60 updates a second */
        uint64_t now = sceKernelGetProcessTime();
        float dt = (float)(now - last) / 1000000.0f;
        last = now;

        uint32_t b = pad_buttons();
        if (now - beat > 10000000) {        /* every 10 s */
            beat = now;
            LOG("alive: pad state 0x%x buttons 0x%x armed %d", g_pad_state, b, armed);
        }
        const uint32_t l3 = ORBIS_PAD_BUTTON_L3;
        int real = (b & (l3 | ORBIS_PAD_BUTTON_R3)) == (l3 | ORBIS_PAD_BUTTON_R3);
        int test = (b & (l3 | ORBIS_PAD_BUTTON_SQUARE)) == (l3 | ORBIS_PAD_BUTTON_SQUARE);

        int stop = (b & (l3 | ORBIS_PAD_BUTTON_TRIANGLE)) == (l3 | ORBIS_PAD_BUTTON_TRIANGLE);

        if (!real && !test && !stop) {
            combo_since = 0;
            latch = 0;
        } else if (!combo_since) {
            combo_since = now;
            LOG("combo seen, buttons 0x%x", b);
        } else if (!latch && now - combo_since > 1000000) {
            latch = 1;                      /* once per press */
            if (stop && armed) {
                g_hold_r3 = 0;
                restore();
                armed = 0;
                LOG("stopped, game restored");
                NotifyStatic(TEX_ICON_SYSTEM, "New Year: stopped. Restart the race.");
            } else if (!stop && !armed) {
                int bots = 0;
                double left = test ? 90.0 : seconds_to_new_year();
                int wrong = strncmp(g_title, "CUSA16105", 9) != 0;
                cars = wrong ? 0 : count_cars(&bots);
                LOG("arming: title '%s' cars %d bots %d left %d s", g_title, cars, bots, (int)left);
                int result = 0;
                if (wrong) {
                    Notify(TEX_ICON_SYSTEM, "New Year: this is %s, not CUSA16105", g_title);
                } else if (!bots) {
                    NotifyStatic(TEX_ICON_SYSTEM, "New Year: no bots. Arm on the grid.");
                } else if ((result = install()) != 0) {
                    LOG("install failed: %d", result);
                    Notify(TEX_ICON_SYSTEM, "New Year: cannot patch (%s). Restart the game.",
                           result == -1 ? "code differs" : "memory locked");
                } else {
                    memset(&s, 0, sizeof(s));
                    target = sceKernelGetProcessTime() / 1000000.0 + left;
                    warned = greeted = 0;
                    armed = 1;
                    g_hold_r3 = 1;          /* rear view from this moment on */
                    LOG("holding R3 (rear view)");
                    last = sceKernelGetProcessTime();
                    Notify(TEX_ICON_SYSTEM, "New Year armed: %d bots, %d min to go",
                           bots, (int)(left > 0 ? left / 60 : 0));
                }
            }
        }

        if (!armed) continue;

        double left = target - now / 1000000.0;
        float revs, steer;
        uint32_t mask;
        frame(&s, left, dt > 0.5f ? 0.5f : dt, &revs, &mask, &steer);

        for (int g = 0; g < 4; g++) set_f(V_REVS + 4 * g, revs);
        set_f(V_STEER, steer);
        set_u(V_MASK, mask);
        set_u(V_LAMPS, 1);
        set_f(V_HOLD, 1.0f);                /* last: everything else is ready */

        if (!warned && left <= BUILD_UP + 20 && left > 0) {
            NotifyStatic(TEX_ICON_SYSTEM, "UNPAUSE THE GAME NOW");
            warned = 1;
            LOG("unpause notice, %d s left", (int)left);
        }
        if (!greeted && left <= 0) {
            NotifyStatic(TEX_ICON_SYSTEM, "HAPPY NEW YEAR!");
            greeted = 1;
        }
    }

    g_hold_r3 = 0;
    restore();
    scePthreadExit(NULL);
    return NULL;
}

/* ---- entry points -------------------------------------------------------- */
s32 attr_public plugin_load(s32 argc, const char *argv[])
{
    (void)argc;
    (void)argv;

    LOG("plugin_load");
    struct proc_info info;
    memset(&info, 0, sizeof(info));
    if (sys_sdk_proc_info(&info) != 0) {
        LOG("sys_sdk_proc_info failed");
        NotifyStatic(TEX_ICON_SYSTEM, "PC3 New Year: cannot read process info");
        return 0;
    }
    memcpy(g_title, info.titleid, 9);
    g_base = (uintptr_t)info.base_address;
    LOG("title '%s' base 0x%lx", g_title, (long)g_base);
    NotifyStatic(TEX_ICON_SYSTEM, "PC3 New Year loaded");

    sceSysmoduleLoadModuleInternal(ORBIS_SYSMODULE_INTERNAL_SYSTEM_SERVICE);
    sceSysmoduleLoadModuleInternal(ORBIS_SYSMODULE_INTERNAL_PAD);

    g_running = 1;
    g_thread_ok = scePthreadCreate(&g_thread, NULL, show_thread, NULL, "pc3_newyear") == 0;
    LOG("thread %s", g_thread_ok ? "started" : "FAILED to start");
    return 0;
}

s32 attr_public plugin_unload(s32 argc, const char *argv[])
{
    (void)argc;
    (void)argv;
    g_running = 0;
    if (g_thread_ok) scePthreadJoin(g_thread, NULL);
    return 0;
}

s32 attr_module_hidden module_start(s64 argc, const void *args)
{
    (void)argc;
    (void)args;
    return 0;
}

s32 attr_module_hidden module_stop(s64 argc, const void *args)
{
    (void)argc;
    (void)args;
    return 0;
}
