// memprobe: reports System-group resource-limit usage (via Atmosphère's
// pm:dmnt extension) and per-process memory, optionally launches a sysmodule
// and reports again. Output: screen, nxlink stdio, sdmc:/memprobe.txt.
#include <switch.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdarg.h>

#define SA_ID 0x4200000000004150ULL
static FILE *g_log;

static void out(const char *fmt, ...) {
    va_list ap; va_start(ap, fmt); vprintf(fmt, ap); va_end(ap);
    if (g_log) { va_start(ap, fmt); vfprintf(g_log, fmt, ap); va_end(ap); fflush(g_log); }
    consoleUpdate(NULL);
}

static Result limit_info(u32 group, u32 res, s64 *cur, s64 *lim) {
    const struct { u32 group, resource; } in = { group, res };
    struct { s64 cur, lim; } o;
    Result rc = serviceDispatchInOut(pmdmntGetServiceSession(), 65001, in, o);
    if (R_SUCCEEDED(rc)) { *cur = o.cur; *lim = o.lim; }
    return rc;
}

static void report_limits(const char *tag) {
    static const char *names[] = { "Memory", "Threads", "Events", "TransferMem", "Sessions" };
    out("== %s: System group resource limit ==\n", tag);
    for (u32 r = 0; r < 5; r++) {
        s64 cur = 0, lim = 0;
        Result rc = limit_info(0, r, &cur, &lim);
        if (R_FAILED(rc)) { out("  %-11s rc=0x%x\n", names[r], rc); continue; }
        if (r == 0)
            out("  %-11s used %8.3f MiB / %8.3f MiB  FREE %8.3f MiB (%lld B)\n", names[r],
                cur / 1048576.0, lim / 1048576.0, (lim - cur) / 1048576.0, (long long)(lim - cur));
        else
            out("  %-11s %lld / %lld  free %lld\n", names[r], (long long)cur, (long long)lim, (long long)(lim - cur));
    }
    u64 tot = 0, used = 0;
    if (R_SUCCEEDED(svcGetSystemInfo(&tot, SystemInfoType_TotalPhysicalMemorySize, INVALID_HANDLE, PhysicalMemorySystemInfo_System)) &&
        R_SUCCEEDED(svcGetSystemInfo(&used, SystemInfoType_UsedPhysicalMemorySize, INVALID_HANDLE, PhysicalMemorySystemInfo_System)))
        out("  System pool: used %.3f / %.3f MiB, free %.3f MiB\n", used / 1048576.0, tot / 1048576.0, (tot - used) / 1048576.0);
}

static void report_processes(void) {
    u64 pids[128]; s32 n = 0;
    if (R_FAILED(svcGetProcessList(&n, pids, 128))) { out("process list failed\n"); return; }
    out("== processes with >=256 KiB used (program id, used KiB) ==\n");
    for (s32 i = 0; i < n; i++) {
        const u64 pid = pids[i];
        struct { NcmProgramLocation loc; u8 status[0x10]; } o;
        Handle h = INVALID_HANDLE;
        Result rc = serviceDispatchInOut(pmdmntGetServiceSession(), 65000, pid, o,
            .out_handle_attrs = { SfOutHandleAttr_HipcCopy }, .out_handles = &h);
        if (R_FAILED(rc)) continue;
        u64 used = 0;
        svcGetInfo(&used, InfoType_UsedMemorySize, h, 0);
        svcCloseHandle(h);
        if (used >= 0x40000)
            out("  %016lx %7lu\n", o.loc.program_id, used / 1024);
    }
}

int main(int argc, char **argv) {
    consoleInit(NULL);
    nxlinkStdio();
    g_log = fopen("sdmc:/memprobe.txt", "w");
    padConfigureInput(1, HidNpadStyleSet_NpadStandard);
    PadState pad; padInitializeDefault(&pad);

    Result rc = pmdmntInitialize();
    if (R_FAILED(rc)) out("pmdmntInitialize rc=0x%x\n", rc);
    rc = pmshellInitialize();
    if (R_FAILED(rc)) out("pmshellInitialize rc=0x%x\n", rc);

    report_limits("now");
    report_processes();

    u64 pid = 0;
    if (R_SUCCEEDED(pmdmntGetProcessId(&pid, SA_ID))) {
        out("sys-autopilot already running (pid %lu)\n", pid);
    } else {
        const NcmProgramLocation loc = { .program_id = SA_ID, .storageID = NcmStorageId_None };
        rc = pmshellLaunchProgram(0, &loc, &pid);
        out("launch sys-autopilot: rc=0x%x pid=%lu\n", rc, pid);
        if (R_SUCCEEDED(rc)) {
            svcSleepThread(3000000000ULL);
            out("still running after 3s: %s\n",
                R_SUCCEEDED(pmdmntGetProcessId(&pid, SA_ID)) ? "yes" : "NO (exited/crashed)");
            report_limits("after launch");
        }
    }
    out("MEMPROBE DONE. + ile cik.\n");
    if (g_log) fclose(g_log);
    g_log = NULL;

    for (int t = 0; t < 600 && appletMainLoop(); t++) {  // ~30 s then exit
        padUpdate(&pad);
        if (padGetButtonsDown(&pad) & HidNpadButton_Plus) break;
        svcSleepThread(50000000ULL);
    }
    pmshellExit(); pmdmntExit();
    consoleExit(NULL);
    return 0;
}
