FROM alpine:3.22

RUN sed -i 's|https://dl-cdn.alpinelinux.org/alpine|https://mirror.yandex.ru/mirrors/alpine|' /etc/apk/repositories \
    && apk add --no-cache build-base linux-virt linux-virt-dev \
       qemu-system-x86_64 busybox-static cpio kmod

RUN apk add --no-cache linux-headers

WORKDIR /work
COPY zeroblock.c Makefile check.c vm-init.sh run-vm.sh ./

RUN set -eu; \
    kernel=$(ls /lib/modules); \
    make KDIR="/lib/modules/$kernel/build" LDFLAGS=-static; \
    mkdir -p /opt/lab05/root/bin /opt/lab05/root/dev /opt/lab05/root/proc /opt/lab05/root/sys; \
    cp /bin/busybox.static /opt/lab05/root/bin/busybox; \
    for applet in $(/bin/busybox.static --list); do \
        [ "$applet" = busybox ] || ln -s busybox "/opt/lab05/root/bin/$applet"; \
    done; \
    cp zeroblock.ko check /opt/lab05/root/; \
    cp vm-init.sh /opt/lab05/root/init; \
    chmod +x /opt/lab05/root/init; \
    mknod -m 600 /opt/lab05/root/dev/console c 5 1; \
    cd /opt/lab05/root; \
    find . -print0 | cpio --null -o -H newc | gzip > /opt/lab05/initramfs.gz

CMD ["sh", "/work/run-vm.sh"]
