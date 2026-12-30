# SPDX-License-Identifier: GPL-3.0-or-later
# POST_MODULE_SCRIPT_FILE: stops the flow after synthesis if a RAM of jtframe_de25_dual_ram.v became registers.
# By hand on a finished build: tclsh jtframe_ram_check.tcl <report or log>

# Allowed by their full names: 8 words of 4 bits each, taitox's two mailboxes (NOTES.md, "RAM inference")
set jtframe_ram_small {
    sys_top|emu|u_game|u_game|u_snd|u_hawk|u_mailbox|u_share|u_ram|u_mem|g_one.u_tdp|mem
    sys_top|emu|u_game|u_game|u_snd|u_sup|u_syt|u_mailbox|u_share|u_ram|u_mem|g_one.u_tdp|mem
}

# The messages "is uninferred" on that file. 276004, a RAM too small for a block, is no fault
proc jtframe_ram_lost { text } {
    global jtframe_ram_small
    set bad {}
    foreach l [split $text \n] {
        if { [regexp {\((2760\d\d)\): RAM logic "([^"]+)" is uninferred.*jtframe_de25_dual_ram\.v} $l - id name] && $id ne "276004" &&
             [lsearch -exact $jtframe_ram_small $name] < 0 } {
            lappend bad "$id $name"
        }
    }
    return [lsort -unique $bad]
}

proc jtframe_ram_check { file } {
    if { [catch { open $file } fh] } { return "no synthesis report $file" }
    set text [read $fh]
    close $fh
    if { ![regexp {Synthesis Status|quartus_syn} $text] } { return "$file is no synthesis report" }
    set bad [jtframe_ram_lost $text]
    if { [llength $bad] == 0 } { return "" }
    return "a two-port RAM became registers (target/de25/NOTES.md, \"RAM inference\"): [join $bad {; }]"
}

if { [info commands post_message] ne "" } {
    foreach { module project revision } $quartus(args) break
    if { $module eq "quartus_syn" } {
        set msg [jtframe_ram_check output_files/$revision.syn.rpt]
        if { $msg ne "" } { post_message -type error "jtframe_ram_check: $msg"; qexit -error }
        post_message "jtframe_ram_check: every two-port RAM is block RAM, or allowed here by name"
    }
} else {
    set msg [jtframe_ram_check [lindex $argv 0]]
    puts [expr { $msg eq "" ? "ok" : "FAIL: $msg" }]
    exit [expr { $msg ne "" }]
}
