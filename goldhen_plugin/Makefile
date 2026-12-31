# Standalone GoldHEN plugin build for pc3_newyear.
# Uses the GoldHEN SDK, plugin common code and OpenOrbis toolchain installed
# under $(HOME)/proj/git/goldhen.

GOLDHEN_ROOT := $(HOME)/proj/git/goldhen
TOOLCHAIN    := $(GOLDHEN_ROOT)/OpenOrbis/OpenOrbis/PS4Toolchain
GH_SDK       := $(GOLDHEN_ROOT)/SDK
COMMON_DIR   := $(GOLDHEN_ROOT)/Plugins/common

DEBUG_FLAGS = -D__FINAL__=1
LOG_TYPE    = -D__USE_PRINTF__
BUILD_TYPE  = _final

ifeq ($(DEBUG),1)
    DEBUG_FLAGS = -D__FINAL__=0
    BUILD_TYPE  = _debug
endif

OUTPUT_PRX := pc3_newyear
NAME       := $(OUTPUT_PRX)$(if $(filter 1,$(DEBUG)),_debug,)
BUILD      := $(CURDIR)/build
BIN        := $(CURDIR)/bin
TARGET     := $(BIN)/$(NAME).prx
TARGET_ELF := $(BIN)/$(NAME)

LIBS := -lSceLibcInternal -lGoldHEN_Hook -lkernel -lSceSysmodule \
        -lScePad -lSceSystemService -lSceUserService -lm

EXTRAFLAGS := $(DEBUG_FLAGS) $(LOG_TYPE) -fcolor-diagnostics -Wall -O2

CFLAGS   := --target=x86_64-pc-freebsd12-elf -fPIC -funwind-tables -c \
            -mstackrealign $(EXTRAFLAGS) -include stdbool.h -isysroot $(TOOLCHAIN) \
            -isystem $(TOOLCHAIN)/include \
            -I$(GH_SDK)/include -I$(COMMON_DIR)
LDFLAGS  := -m elf_x86_64 -pie --script $(TOOLCHAIN)/link.x -e _init \
            --eh-frame-hdr -L$(TOOLCHAIN)/lib -L$(GH_SDK) $(LIBS)

OBJS := $(BUILD)/main.o $(BUILD)/plugin_common.o

UNAME_S := $(shell uname -s)
ifeq ($(UNAME_S),Linux)
    CC := clang
    LD := ld.lld
    CDIR := linux
endif
ifeq ($(UNAME_S),Darwin)
    CC := /usr/local/opt/llvm/bin/clang
    LD := /usr/local/opt/llvm/bin/ld.lld
    CDIR := macos
endif

$(TARGET): $(OBJS)
	@mkdir -p $(BIN)
	$(LD) $(GH_SDK)/build/crtprx.o $(OBJS) -o $(TARGET_ELF).elf $(LDFLAGS)
	$(TOOLCHAIN)/bin/$(CDIR)/create-fself -in=$(TARGET_ELF).elf \
		-out=$(TARGET_ELF).oelf --lib=$(TARGET) --paid 0x3800000000000011

$(BUILD)/%.o: $(CURDIR)/%.c
	@mkdir -p $(BUILD)
	$(CC) $(CFLAGS) -o $@ $<

$(BUILD)/plugin_common.o: $(COMMON_DIR)/plugin_common.c
	@mkdir -p $(BUILD)
	$(CC) $(CFLAGS) -o $@ $<

.PHONY: clean
.DEFAULT_GOAL := all

all: $(TARGET)

clean:
	rm -rf $(BUILD) $(BIN)
