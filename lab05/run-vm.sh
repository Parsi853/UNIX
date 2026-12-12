#!/bin/sh
set -eu

log=$(mktemp)
trap 'rm -f "$log"' 0
trap 'exit 130' INT
trap 'exit 143' TERM

status=0
timeout 120 qemu-system-x86_64 \
    -accel tcg -cpu max -m 256 -smp 2,sockets=2,cores=1,threads=1 \
    -nographic -monitor none -no-reboot -nic none \
    -kernel /boot/vmlinuz-virt -initrd /opt/lab05/initramfs.gz \
    -append 'console=ttyS0 rdinit=/init loglevel=4 panic=-1' >"$log" 2>&1 || status=$?
cat "$log"
if [ "$status" -ne 0 ] || ! grep -q '^LAB05_RESULT=PASS' "$log"; then
    printf 'Проверка модуля не завершилась успешно.\n' >&2
    exit 1
fi
