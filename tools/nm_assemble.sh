#!/bin/sh
# Assemble every .s under build/nm/asm (written by tools/nonmatching.py).
# Usage: nm_assemble.sh "ASSEMBLER COMMAND"
set -e
AS="$1"
find build/nm/asm -name '*.s' | while read -r f; do
    $AS "$f" -o "$f.o"
done
