# Pursuit Force decompilation - build
#
#   make setup    check baserom/EBOOT.BIN, write config/, split it with splat
#   make          reassemble + relink build/EBOOT.BIN and check it is byte-identical
#   make nonmatching  build build/nm/EBOOT.BIN: the game with every function in src/
#                 compiled from C (any size; relinked as a relocatable PRX)
#   make assets   convert all game assets to open formats in out/
#   make clean    remove build output (keeps config/ and the split asm)
#   make distclean  remove everything generated, including the split
#
# Requirements: python3 (+ requirements.txt); the pspdev toolchain (psp-as,
# psp-ld, psp-objcopy, psp-prxgen), normally through the Docker image (see
# Dockerfile); ffmpeg only for ATRAC3plus music/cutscene audio.

PYTHON   ?= python3
SPLAT    ?= $(PYTHON) -m splat

# TOOLCHAIN=psp (default): pspdev's GNU binutils, the only assembler that knows the
# PSP's VFPU instructions; run inside the Docker image (see Dockerfile / README).
# TOOLCHAIN=llvm: LLVM built with the MIPS target (only for code without VFPU).
TOOLCHAIN ?= psp
ifeq ($(TOOLCHAIN),llvm)
AS       := llvm-mc -triple=mipsel-unknown-elf -mcpu=mips2 -filetype=obj -I include
LD       := ld.lld -m elf32ltsmip
OBJCOPY  := llvm-objcopy
else
AS       := psp-as -EL -march=allegrex -mno-pdr -I include
LD       := psp-ld
OBJCOPY  := psp-objcopy
endif

BASEROM  := baserom/EBOOT.BIN
TARGET   := build/EBOOT.BIN
GAME     := Pursuit Force (USA) (PSP) (PSN)/PSP_GAME

# Objects are only post-processed so they keep the exact layout of the
# original file: no default 16-byte section alignment, no assembler metadata.
FIXOBJ   := $(OBJCOPY) --set-section-alignment .text=4 --set-section-alignment .data=1 \
            --set-section-alignment .rodata=1 --set-section-alignment .bss=1 \
            --remove-section .MIPS.abiflags --remove-section .reginfo --remove-section .pdr \
            --remove-section .gnu.attributes --remove-section '.mdebug.*'

ASM_SRCS := $(shell find asm src -name '*.s' 2>/dev/null)
BIN_SRCS := $(shell find bin -name '*.bin' ! -name '*.*bin.bin' 2>/dev/null)
OBJS     := $(ASM_SRCS:%=build/%.o) $(BIN_SRCS:%=build/%.o)

.PHONY: FORCE all setup assets clean distclean check nonmatching

all: check

setup: $(BASEROM)
	$(PYTHON) tools/configure.py $(BASEROM)
	$(SPLAT) split config/EBOOT.yaml

check: $(TARGET)
	@sha1sum -c config/EBOOT.sha1 && echo "OK: $(TARGET) matches the original"

# The code is split and linked relocated to 0x08800000 (see tools/prxreloc.py);
# undoing the relocation gives back the original module, byte for byte.
build/EBOOT.reloc.bin: $(OBJS) build/EBOOT.ld
	$(LD) --no-check-sections -T build/EBOOT.ld \
	      -T config/undefined_syms_auto.txt -T config/undefined_funcs_auto.txt \
	      $(OBJS) -o build/EBOOT.elf
	$(OBJCOPY) -O binary --remove-section .got build/EBOOT.elf $@

$(TARGET): build/EBOOT.reloc.bin
	$(PYTHON) tools/prxreloc.py --undo $< $@

build/%.s.o: %.s
	@mkdir -p $(dir $@)
	$(PYTHON) tools/asm_compat.py $< build/$<
	$(AS) build/$< -o $@
	$(FIXOBJ) $@

build/%.bin.o: %.bin
	@mkdir -p $(dir $@)
	printf '.section .data, "wa"\n.incbin "%s"\n' "$<" > $@.s
	$(AS) $@.s -o $@
	$(FIXOBJ) $@

# ---- NON_MATCHING build --------------------------------------------------
# Functions written in C (src/**/*.c) replace their assembly versions; the
# result is relinked at address 0 with relocations kept (-q) and turned into a
# PRX by PSPSDK's psp-prxgen. Original code and data keep their addresses;
# the C versions go after .bss (see tools/nonmatching.py).
#
# NM_CC=snc (default): the C is compiled beforehand on Windows by
#   `python tools/snc_compile.py` with SN Systems pspsnc (16-byte aligned stack
#   and calling convention identical to the game). Make only checks it is there.
# NM_CC=gcc: compile with pspdev's psp-gcc inside Docker. Quick, but GCC keeps
#   the stack only 8-byte aligned, which game VFPU code called from C may not
#   tolerate on real hardware.
NM_CC    ?= snc
CC       := psp-gcc
CFLAGS   := -O2 -G0 -Wall -Wno-unused -fno-strict-aliasing -fno-builtin -ffreestanding \
            -mno-abicalls -fno-pic -I include -I src
NM_C     := $(shell find src -name '*.c' 2>/dev/null)
NM_COBJS := $(NM_C:%=build/nm/%.o)
# m2c drafts from `python tools/m2c_auto.py` (build/nm/auto/*.o, one per
# function), merged into one object. NM_AUTO=0 builds without them;
# NM_AUTO_LIST=FILE uses only the objects listed in FILE (for bisecting).
NM_AUTO  ?= 1
NM_AUTO_LIST ?=
NM_AUTO_OBJS := $(if $(filter 1,$(NM_AUTO)),$(if $(NM_AUTO_LIST),$(shell cat $(NM_AUTO_LIST)),$(wildcard build/nm/auto/*.o)))
ifneq ($(NM_AUTO_OBJS),)
NM_COBJS += build/nm/auto.o
endif
NM_HDRS  := $(shell find include src -name '*.h' 2>/dev/null)

nonmatching: build/nm/EBOOT.BIN

ifeq ($(NM_CC),gcc)
build/nm/%.c.o: %.c $(NM_HDRS)
	@mkdir -p $(dir $@)
	$(CC) $(CFLAGS) -c $< -o $@
else
build/nm/%.c.o:
	@echo "Missing $@: run 'python tools/snc_compile.py' on Windows first (or make NM_CC=gcc)"; false
endif

build/nm/auto.o: FORCE
	$(LD) -r -o $@ $(NM_AUTO_OBJS)

FORCE:

build/nm/EBOOT.elf: FORCE $(NM_COBJS) $(ASM_SRCS) tools/nonmatching.py build/EBOOT.ld
	@mkdir -p build/nm
	$(if $(NM_COBJS),psp-nm -g --defined-only $(NM_COBJS) | awk 'NF==3 {print $$3}',true) > build/nm/c_funcs.txt
	$(PYTHON) tools/nonmatching.py --c-funcs build/nm/c_funcs.txt --out build/nm $(NM_COBJS)
	sh tools/nm_assemble.sh "$(AS)"
	$(LD) -q -T build/nm/EBOOT.ld `find build/nm/asm -name '*.o'` $(NM_COBJS) -o $@

build/nm/EBOOT.BIN: build/nm/EBOOT.elf
	psp-prxgen $< $@
	@echo "OK: $@ (non-matching: $$(wc -w < build/nm/c_funcs.txt) symbol(s) from C)"

$(BASEROM):
	@echo "Missing $(BASEROM): see README.md, 'Setup'."; false

assets:
	$(PYTHON) tools/pspptx2png.py --scan "$(GAME)/USRDIR" -o out/textures_embedded
	find "$(GAME)" -name '*.pspptx' -print0 | xargs -0 $(PYTHON) tools/pspptx2png.py -o out/textures
	$(PYTHON) tools/audio2wav.py "$(GAME)" -o out/audio
	$(PYTHON) tools/psp3d2obj.py "$(GAME)/USRDIR" -o out/models
	$(PYTHON) tools/char2gltf.py --all "$(GAME)/USRDIR/Data/Characters" -o out
	$(PYTHON) tools/text2txt.py "$(GAME)/USRDIR/Data/Text" -o out/text
	find "$(GAME)" -name '*.inp' -print0 | xargs -0 $(PYTHON) tools/inp2txt.py -o out/data
	$(PYTHON) tools/tables2txt.py "$(GAME)/USRDIR/Data" -o out/data
	$(PYTHON) tools/font2png.py "$(GAME)/USRDIR/Data/Fonts/"*.pspppfnt -o out/fonts
	$(PYTHON) tools/pmf2mp4.py "$(GAME)/USRDIR/MOVIES/"*.pmf -o out/movies

clean:
	rm -rf build/*.elf build/*.bin $(TARGET) build/asm build/src build/bin

distclean:
	rm -rf build asm bin include/include_asm.h include/labels.inc include/macro.inc \
	       config/EBOOT.yaml config/symbol_addrs_imports.txt config/undefined_*_auto.txt
