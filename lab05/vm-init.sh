#!/bin/sh
set -eu

mount -t proc proc /proc
mount -t sysfs sysfs /sys
mount -t devtmpfs devtmpfs /dev

finish() {
    status=$?
    if [ "$status" -eq 0 ]; then
        printf 'LAB05_RESULT=PASS\n'
    else
        printf 'LAB05_RESULT=FAIL\n'
        dmesg | tail -n 25
    fi
    poweroff -f
}
trap finish 0

printf 'Запущено отдельное ядро Linux %s\n' "$(uname -r)"
if insmod /zeroblock.ko size_mb=0; then
    printf 'Ошибка: модуль принял недопустимый размер.\n' >&2
    exit 1
fi
if insmod /zeroblock.ko size_mb=4097; then
    printf 'Ошибка: модуль принял слишком большой размер.\n' >&2
    exit 1
fi
printf 'Неверные параметры модуля отклонены.\n'

for size in 64 2; do
    insmod /zeroblock.ko size_mb="$size"
    [ -b /dev/zeroblock ]
    /check "$size"
    dd if=/dev/zeroblock bs=32 count=1 2>/dev/null | hexdump -C
    rmmod zeroblock
    [ ! -e /sys/block/zeroblock ]
    printf 'Модуль выгружен, устройство удалено.\n'
done

insmod /zeroblock.ko
[ -b /dev/zeroblock ]
rmmod zeroblock
printf 'Повторная загрузка с размером по умолчанию выполнена успешно.\n'
