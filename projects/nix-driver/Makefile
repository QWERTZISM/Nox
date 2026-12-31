# SPDX-License-Identifier: MIT
# nixdrv kernel module: Nox policy object + C glue shim.
#
# Build against the running kernel's headers:
#   make
# Build against a specific header tree (e.g. extracted Ubuntu
# headers, whose generic dir expects the common headers as a
# sibling: .../usr/src/linux-headers-6.8.0-163 next to
# .../usr/src/linux-headers-6.8.0-163-generic):
#   make KDIR=$HOME/workspace/toolchains/kernel-6.8/root/usr/src/linux-headers-6.8.0-163-generic
# or directly through kbuild:
#   make -C $KDIR M=$PWD modules
# NXC is the Nox compiler used for driver.nx; it defaults to
# ../../nxc-self relative to this directory. When overriding NXC,
# give an absolute path: the kbuild sub-make runs inside $(KDIR),
# so a relative override would resolve against the wrong tree.

ifeq ($(KERNELRELEASE),)

NXC ?= ../../nxc-self
KDIR ?= /lib/modules/$(shell uname -r)/build

.PHONY: all modules clean
all: modules

modules:
	$(MAKE) -C $(KDIR) M=$(CURDIR) NXC=$(abspath $(NXC)) modules

clean:
	$(MAKE) -C $(KDIR) M=$(CURDIR) clean
	rm -f driver_nx.o

else

obj-m += nixdrv.o
nixdrv-y := shim.o driver_nx.o

# $(src) is this directory (absolute under M=), so the default
# compiler path resolves the same however kbuild was invoked.
NXC ?= $(src)/../../nxc-self

$(obj)/driver_nx.o $(obj)/.driver_nx.o.cmd &: $(src)/driver.nx
	$(NXC) obj $< --freestanding --target x86_64 -O2 -o $(obj)/driver_nx.o
	@# ($@ is not used: with a grouped target it names
	@# whichever target triggered the recipe.)
	@# modpost expects a .cmd file beside every object in the
	@# composite module; record the command the way if_changed
	@# would have, so rebuild checks and modpost both work.
	@echo 'savedcmd_$(obj)/driver_nx.o := $(NXC) obj $< --freestanding --target x86_64 -O2 -o $(obj)/driver_nx.o' > $(obj)/.driver_nx.o.cmd

clean-files := driver_nx.o

endif
