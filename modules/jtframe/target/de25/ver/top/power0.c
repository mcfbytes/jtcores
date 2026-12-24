/* SPDX-License-Identifier: GPL-3.0-or-later */

/* A VPI module for Icarus: registers and memories without an initial value start at 0, as they do in the FPGA */
#include <stdlib.h>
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

static void reg(void)
{
    s_vpi_systf_data d = { vpiSysTask, 0, "$power0", call, NULL, NULL, NULL };
    vpi_register_systf(&d);
}

void (*vlog_startup_routines[])(void) = { reg, NULL };
