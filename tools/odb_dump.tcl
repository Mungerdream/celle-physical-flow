# Dump OpenROAD's own view of placement + pin geometry, as plain text.
#   openroad -no_init -exit odb_dump.tcl <out.txt> <def> <tech.lef> <cells.lef>
# Plain text on purpose: building JSON in Tcl is where these dumps usually die.
# Every optional API call is wrapped so a missing binding degrades to "" instead
# of aborting the run.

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

set out  [lindex $argv 0]
set defp [lindex $argv 1]
set lefs [lrange $argv 2 end]

foreach l $lefs { read_lef $l }
read_def $defp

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
