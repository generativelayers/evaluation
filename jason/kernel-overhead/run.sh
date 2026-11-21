#!/usr/bin/env bash
# Runs the kernel-overhead agent and measures the used heap after a full garbage collection at
# each phase(...) mark the agent prints (jcmd GC.run, then GC.heap_info).
# Writes results/run.log (agent output) and results/memory.txt.
# Requires a JDK (java, jcmd) and Maven on the PATH; works in Git Bash on Windows.
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p results
LOG=results/run.log

mvn -q clean compile dependency:copy-dependencies -DoutputDirectory=target/lib
SEP=$(java -XshowSettings:properties -version 2>&1 | awk '/path.separator/ {print $3}')
CP="target/classes${SEP}target/lib/*"

# user.home points into target/ so that no personal Jason settings (~/.jason) are read or logged.
java -Xms2g -Xmx2g -Duser.home=target -Djava.util.logging.config.file=logging.properties \
     -cp "$CP" gl.adapter.jason.MASLauncher kernel_overhead.mas2j > "$LOG" 2>&1 &

pid=""
until [ -n "$pid" ]; do
    sleep 1
    pid=$(jcmd -l | awk '/gl.adapter.jason.MASLauncher/ {print $1; exit}')
done

used_kb() {
    jcmd "$pid" GC.run > /dev/null
    jcmd "$pid" GC.run > /dev/null
    jcmd "$pid" GC.heap_info | sed -n 's/.*used \([0-9]*\)K.*/\1/p' | head -1
}

declare -A used
for phase in memory_start memory_direct memory_governed; do
    until grep -q "phase($phase," "$LOG"; do sleep 1; done
    used[$phase]=$(used_kb)
done
n=$(sed -n 's/.*phase(memory_start,lifecycles(\([0-9]*\))).*/\1/p' "$LOG")

wait

{
    echo "lifecycles: $n"
    echo "used heap after full GC (KB): start ${used[memory_start]}, after direct ${used[memory_direct]}, after governed ${used[memory_governed]}"
    awk -v s="${used[memory_start]}" -v d="${used[memory_direct]}" -v g="${used[memory_governed]}" -v n="$n" 'BEGIN {
        direct = (d - s) * 1024 / n; governed = (g - d) * 1024 / n;
        printf "direct adoption: %.0f bytes per lifecycle\n", direct;
        printf "governed:        %.0f bytes per lifecycle\n", governed;
        printf "GL extra:        %.0f bytes per lifecycle\n", governed - direct }'
} > results/memory.txt
cat results/memory.txt
grep '^round(' "$LOG"
