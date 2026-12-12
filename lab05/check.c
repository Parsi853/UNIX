#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <linux/fs.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <unistd.h>

static const char *device = "/dev/zeroblock";

static void fail(const char *message)
{
    fprintf(stderr, "Ошибка проверки: %s\n", message);
    exit(1);
}

static void check_read(int fd, void *buffer, size_t count, off_t offset)
{
    memset(buffer, 0xa5, count);
    if (pread(fd, buffer, count, offset) != (ssize_t)count)
        fail("не удалось прочитать весь запрошенный буфер");

    for (size_t i = 0; i < count; ++i) {
        if (((unsigned char *)buffer)[i] != 0)
            fail("в прочитанном буфере найден ненулевой байт");
    }
}

int main(int argc, char **argv)
{
    struct stat info;
    uint64_t capacity;
    void *buffer;
    int readonly;
    int fd;
    unsigned long expected_mb;
    char *end;

    if (argc != 2) {
        fprintf(stderr, "Запуск: ./check РАЗМЕР_В_МИБ\n");
        return 2;
    }
    errno = 0;
    expected_mb = strtoul(argv[1], &end, 10);
    if (errno || *end || expected_mb < 1 || expected_mb > 4096) {
        fprintf(stderr, "Размер должен быть целым числом от 1 до 4096 МиБ.\n");
        return 2;
    }

    if (stat(device, &info) || !S_ISBLK(info.st_mode))
        fail("/dev/zeroblock должен быть блочным устройством");
    fd = open(device, O_RDONLY);
    if (fd < 0)
        fail("не удалось открыть устройство для чтения");
    if (ioctl(fd, (int)BLKGETSIZE64, &capacity) || capacity != expected_mb * 1024 * 1024)
        fail("объявлен неверный размер устройства");
    if (ioctl(fd, BLKROGET, &readonly) || readonly != 1)
        fail("устройство не помечено как доступное только для чтения");
    if (posix_memalign(&buffer, 4096, 131072))
        fail("не удалось выделить буфер");

    check_read(fd, buffer, 1, 0);
    check_read(fd, buffer, 513, 7);
    check_read(fd, buffer, 131072, (off_t)capacity / 2);
    check_read(fd, buffer, 4096, (off_t)capacity - 4096);
    if (pread(fd, buffer, 1, (off_t)capacity) != 0)
        fail("в конце устройства ожидался конец файла");
    close(fd);
    puts("Чтение разных размеров и смещений: все байты равны нулю.");

    fd = open(device, O_RDONLY | O_DIRECT);
    if (fd < 0)
        fail("не удалось открыть устройство с O_DIRECT");
    check_read(fd, buffer, 131072, 0);
    close(fd);
    puts("Прямое чтение O_DIRECT: все байты равны нулю.");

    fd = open(device, O_WRONLY | O_DIRECT);
    if (fd >= 0) {
        memset(buffer, 0x5a, 4096);
        ssize_t written = pwrite(fd, buffer, 4096, 0);
        int write_error = errno;
        close(fd);
        if (written != -1 || (write_error != EROFS && write_error != EPERM))
            fail("запись не отклонена защитой блочного устройства");
    } else if (errno != EROFS) {
        fail("запись отклонена по причине, отличной от защиты от записи");
    }
    puts("Запись в защищённое устройство отклонена.");

    for (int child = 0; child < 4; ++child) {
        pid_t pid = fork();
        if (pid < 0)
            fail("не удалось создать процесс проверки");
        if (pid == 0) {
            int input = open(device, O_RDONLY | O_DIRECT);
            if (input < 0)
                _exit(1);
            for (int i = 0; i < 32; ++i)
                check_read(input, buffer, 131072, (i % 8) * 131072);
            close(input);
            _exit(0);
        }
    }
    for (int child = 0; child < 4; ++child) {
        int status;
        if (wait(&status) < 0 || !WIFEXITED(status) || WEXITSTATUS(status))
            fail("ошибка параллельного чтения");
    }
    puts("Параллельное чтение четырьмя процессами выполнено успешно.");

    fd = open(device, O_RDONLY);
    if (fd < 0)
        fail("не удалось повторно открыть устройство для чтения");
    check_read(fd, buffer, 4096, 0);
    close(fd);
    free(buffer);
    puts("Повторное чтение после попытки записи возвращает нули.");
    printf("Проверка устройства размером %lu МиБ завершена успешно.\n", expected_mb);
    return 0;
}
