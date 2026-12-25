/* SPDX-License-Identifier: GPL-3.0-or-later */

/* A VPI module for Icarus.
   $power0(scope): registers and memories without an initial value start at 0, as they do in the FPGA
   $blocks(scope): how many M20K the arrays need, each in its best shape. Arrays of 32 words or less, or of 640 bits
   or less, are left out. Arrays that synthesis removes are counted, so the figure is high
   $lastlines(scope): moves the core's line counter near the end of the picture, to see a whole blanking soon */
#include <stdlib.h>
#include <string.h>
#include <vpi_user.h>

static int count;

static void zero(vpiHandle h)
{
    s_vpi_value v;
    int i, x = 0;
    char *s;
    v.format = vpiBinStrVal;
    vpi_get_value(h, &v);
    s = malloc(vpi_get(vpiSize, h) + 1);
    for (i = 0; v.value.str[i]; i++) {
        s[i] = v.value.str[i] == '1' ? '1' : '0';
        x |= v.value.str[i] != '1' && v.value.str[i] != '0';
    }
    s[i] = 0;
    if (x) {
        v.value.str = s;
        vpi_put_value(h, &v, NULL, vpiNoDelay);
        count++;
    }
    free(s);
}

static void scan(vpiHandle scope)
{
    vpiHandle i, h, w;
    if ((i = vpi_iterate(vpiReg, scope)))
        while ((h = vpi_scan(i))) zero(h);
    if ((i = vpi_iterate(vpiIntegerVar, scope)))
        while ((h = vpi_scan(i))) zero(h);
    if ((i = vpi_iterate(vpiMemory, scope)))
        while ((h = vpi_scan(i))) {
            vpiHandle j = vpi_iterate(vpiMemoryWord, h);
            while (j && (w = vpi_scan(j))) zero(w);
        }
    if ((i = vpi_iterate(vpiInternalScope, scope)))
        while ((h = vpi_scan(i))) scan(h);
}

/* $power0(scope) */
static PLI_INT32 call(PLI_BYTE8 *data)
{
    vpiHandle a = vpi_iterate(vpiArgument, vpi_handle(vpiSysTfCall, NULL));
    (void)data;
    scan(vpi_scan(a));
    vpi_free_object(a);
    vpi_printf("  %d registers and memory words start at 0\n", count);
    return 0;
}

static int blocks(vpiHandle scope, int show)
{
    static const int shape[][2] = { { 512, 40 }, { 1024, 20 }, { 2048, 10 } };
    vpiHandle i, h, j, w;
    int total = 0;
    if ((i = vpi_iterate(vpiMemory, scope)))
        while ((h = vpi_scan(i))) {
            int depth = vpi_get(vpiSize, h), width = 0, best = 0, k, n;
            if ((j = vpi_iterate(vpiMemoryWord, h)) && (w = vpi_scan(j))) {
                width = vpi_get(vpiSize, w);
                vpi_free_object(j);
            }
            if (depth <= 32 || depth * width <= 640) continue;
            for (k = 0; k < 3; k++) {
                n = ((depth + shape[k][0] - 1) / shape[k][0]) * ((width + shape[k][1] - 1) / shape[k][1]);
                if (!best || n < best) best = n;
            }
            total += best;
            if (best >= show) vpi_printf("  %3d M20K: %d x %d, %s\n", best, depth, width, vpi_get_str(vpiFullName, h));
        }
    if ((i = vpi_iterate(vpiInternalScope, scope)))
        while ((h = vpi_scan(i))) total += blocks(h, show);
    return total;
}

static PLI_INT32 call_blocks(PLI_BYTE8 *data)
{
    vpiHandle a = vpi_iterate(vpiArgument, vpi_handle(vpiSysTfCall, NULL));
    (void)data;
    vpi_printf("  %d M20K at most in the arrays of the core\n", blocks(vpi_scan(a), 8));
    vpi_free_object(a);
    return 0;
}

static int timers;

/* the timers of JTFRAME and of the cores with their own: the module and the parameter or line where the blanking starts */
static const struct { const char *module, *param; int line; } timer[] = {
    { "jtframe_vtimer", "VB_START", 0 }, { "jtcps1_timing", NULL, 238 }, { "jtgng_timer", NULL, 496 },
    { "jts16_vtimer", NULL, 224 }, { NULL, NULL, 0 }
};

static void lastlines(vpiHandle scope)
{
    static const char *const names[] = { "vdump", "vrender", "vrender1", "V", NULL };
    vpiHandle i, h;
    s_vpi_value v;
    int k, n, line;
    v.format = vpiIntVal;
    if (vpi_get(vpiType, scope) == vpiModule)
        for (k = 0; timer[k].module; k++)
            if (!strcmp(vpi_get_str(vpiDefName, scope), timer[k].module)) {
                line = timer[k].line;
                if (timer[k].param && (i = vpi_iterate(vpiParameter, scope)))
                    while ((h = vpi_scan(i)))
                        if (!strcmp(vpi_get_str(vpiName, h), timer[k].param)) {
                            vpi_get_value(h, &v);
                            line = v.value.integer;
                        }
                for (n = 0; names[n]; n++)
                    if ((i = vpi_iterate(vpiReg, scope)))
                        while ((h = vpi_scan(i)))
                            if (!strcmp(vpi_get_str(vpiName, h), names[n])) {
                                v.value.integer = line - 8 + n % 3;
                                vpi_put_value(h, &v, NULL, vpiNoDelay);
                                timers++;
                            }
            }
    if ((i = vpi_iterate(vpiInternalScope, scope)))
        while ((h = vpi_scan(i))) lastlines(h);
}

static PLI_INT32 call_lines(PLI_BYTE8 *data)
{
    vpiHandle a = vpi_iterate(vpiArgument, vpi_handle(vpiSysTfCall, NULL));
    (void)data;
    timers = 0;
    lastlines(vpi_scan(a));
    vpi_free_object(a);
    vpi_printf("  %d line counters moved\n", timers);
    return 0;
}

static void reg(void)
{
    s_vpi_systf_data d = { vpiSysTask, 0, "$power0", call, NULL, NULL, NULL };
    s_vpi_systf_data l = { vpiSysTask, 0, "$lastlines", call_lines, NULL, NULL, NULL };
    vpi_register_systf(&d);
    s_vpi_systf_data b = { vpiSysTask, 0, "$blocks", call_blocks, NULL, NULL, NULL };
    vpi_register_systf(&l);
    vpi_register_systf(&b);
}

void (*vlog_startup_routines[])(void) = { reg, NULL };
