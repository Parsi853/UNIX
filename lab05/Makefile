ifneq ($(KERNELRELEASE),)
obj-m := zeroblock.o
else
KDIR ?= /lib/modules/$(shell uname -r)/build
CC ?= cc
CFLAGS ?= -O2 -Wall -Wextra -pedantic

.PHONY: all module clean
all: module check

module:
	$(MAKE) -C $(KDIR) M=$(CURDIR) modules

check: check.c
	$(CC) $(CFLAGS) $(LDFLAGS) -o $@ $<

clean:
	$(MAKE) -C $(KDIR) M=$(CURDIR) clean
	rm -f check
endif
