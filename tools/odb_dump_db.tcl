# Dump placement + pin geometry from an already-loaded odb database.
#   openroad -db 6_final.odb odb_dump_db.tcl <out.txt>
# (ORFS images ship no Python odb bindings and reject `-python` / `-no_init`,
#  so the only reliable route is Tcl on top of the flow's own .odb file.)
proc trycmd {args} {
    if {[catch {uplevel 1 $args} r]} { return "" }
    return $r
}

proc rect4 {r} {
    if {$r eq ""} { return "" }
    set a [trycmd $r xMin]; set b [trycmd $r yMin]
    set c [trycmd $r xMax]; set d [trycmd $r yMax]
    if {$a eq "" || $b eq "" || $c eq "" || $d eq ""} { return "" }
    return "$a $b $c $d"
}

set out [lindex $argv 0]
set blk [ord::get_db_block]
set dbu [trycmd $blk getDefUnits]
if {$dbu eq ""} { set dbu 1000 }

set f [open $out w]
puts $f "#ODB_DUMP v1"
puts $f "dbu $dbu"
set die [rect4 [trycmd $blk getDieArea]]
if {$die ne ""} { puts $f "die $die" }
set core [rect4 [trycmd $blk getCoreArea]]
if {$core ne ""} { puts $f "core $core" }

set ninst 0
set npin 0
foreach inst [$blk getInsts] {
    set nm [trycmd $inst getName]
    set ms [trycmd $inst getMaster]
    set mn [trycmd $ms getName]
    set loc [trycmd $inst getLocation]
    set x [lindex $loc 0]; set y [lindex $loc 1]
    set ori [trycmd $inst getOrient]
    set bb [rect4 [trycmd $inst getBBox]]
    if {$bb eq ""} { set bb "0 0 0 0" }
    puts $f "inst $nm $mn $x $y $ori $bb"
    incr ninst
    foreach it [$inst getITerms] {
        set mt [trycmd $it getMTerm]
        set pn [trycmd $mt getName]
        set ib [rect4 [trycmd $it getBBox]]
        if {$ib ne ""} {
            puts $f "pin $nm $pn $ib"
        } else {
            puts $f "pin $nm $pn"
        }
        incr npin
    }
}
puts $f "summary $ninst $npin"
close $f
puts "wrote $out: $ninst insts, $npin iterms"
