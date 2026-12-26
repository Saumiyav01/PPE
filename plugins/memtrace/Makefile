CFLAGS ?= -O2
PROJECT_ROOT := $(abspath ../..)
LOCAL_SYSROOT := $(PROJECT_ROOT)/.tools/sysroot
ifneq ($(wildcard $(LOCAL_SYSROOT)/usr/bin/pkgconf),)
export PATH := $(LOCAL_SYSROOT)/usr/bin:$(PATH)
export LD_LIBRARY_PATH := $(LOCAL_SYSROOT)/usr/lib/x86_64-linux-gnu$(if $(LD_LIBRARY_PATH),:$(LD_LIBRARY_PATH))
export PKG_CONFIG_SYSROOT_DIR := $(LOCAL_SYSROOT)
export PKG_CONFIG_PATH := $(LOCAL_SYSROOT)/usr/lib/x86_64-linux-gnu/pkgconfig
endif
GLIB_CFLAGS := $(shell pkg-config --cflags glib-2.0)

memtrace.so: memtrace.c qemu-plugin.h qemu-plugin.h.checked
	$(CC) -std=c11 -Wall -Wextra -Wno-unused-parameter -Werror -fPIC -shared $(CFLAGS) $(GLIB_CFLAGS) \
		-o $@ memtrace.c

# The header must be the QEMU v6.2.0 include/qemu/qemu-plugin.h (FACT-QEMU).
qemu-plugin.h.checked: qemu-plugin.h qemu-plugin.h.sha256
	sha256sum -c qemu-plugin.h.sha256
	touch $@

clean:
	rm -f memtrace.so qemu-plugin.h.checked

.PHONY: clean
