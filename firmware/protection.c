#include <errno.h>
#include <stdlib.h>
#include <string.h>

#include "FreeRTOS.h"
#include "queue.h"
#include "task.h"
#include "FreeRTOSUARTConfig.h"
#include "xil_printf.h"
#include "xuartps_hw.h"
#ifdef BMS_NTC_AXI
#include "bms_bench.h"
#include "xil_io.h"
#define NTC_GPIO_BASE 0x41200000U
#ifdef BMS_PACK_AXI
#define CELLS_GPIO_BASE 0x41210000U
#define CURRENT_GPIO_BASE 0x41220000U
#endif
#endif

enum { FAULT_LOW_CELL = 1, FAULT_STALE = 2, LOW_CELL_MV = 3000 };

typedef struct {
    unsigned int sequence;
    int cell_mv[3];
    int reset;
    int extended;
    int current_ma;
    unsigned int ntc_uv;
} Command;

static QueueHandle_t commands;

/* SAMPLE,sequence,cell1_mv,cell2_mv,cell3_mv,current_ma,temp_centi_c */
static int parse_command(char *line, Command *command)
{
    if (strcmp(line, "RESET") == 0) {
        command->reset = 1;
        return 1;
    }
    const int extended = strncmp(line, "BMS_SAMPLE,", 11) == 0;
#ifndef BMS_NTC_AXI
    if (extended) return 0;
#endif
    if (!extended && strncmp(line, "SAMPLE,", 7) != 0) {
        return 0;
    }

    long values[6];
    const long minimum[] = {0, 0, 0, 0, -1000000, extended ? 0 : -10000};
    const long maximum[] = {999999999, 6000, 6000, 6000, 1000000, extended ? 4194303 : 15000};
    char *field = line + (extended ? 11 : 7);
    for (unsigned int index = 0; index < 6; ++index) {
        char *end;
        if ((*field < '0' || *field > '9') && *field != '-') {
            return 0;
        }
        errno = 0;
        values[index] = strtol(field, &end, 10);
        if (errno == ERANGE || field == end ||
            values[index] < minimum[index] || values[index] > maximum[index] ||
            *end != (index == 5 ? '\0' : ',')) {
            return 0;
        }
        field = end + 1;
    }

    command->reset = 0;
    command->extended = extended;
    command->current_ma = (int)values[4];
    command->ntc_uv = extended ? (unsigned int)values[5] : 0;
    command->sequence = (unsigned int)values[0];
    for (unsigned int index = 0; index < 3; ++index) {
        command->cell_mv[index] = (int)values[index + 1];
    }
    return 1;
}

static void receive_task(void *argument)
{
    (void)argument;
    char line[96];
    size_t length = 0;
    int discard = 0;

    for (;;) {
        for (unsigned int count = 0; count < 128 &&
             XUartPs_IsReceiveData(STDIN_BASEADDRESS); ++count) {
            const char ch = (char)XUartPs_ReadReg(STDIN_BASEADDRESS, XUARTPS_FIFO_OFFSET);
            if (ch == '\r' || ch == '\n') {
                if (length != 0 && !discard) {
                    Command command = {0};
                    line[length] = '\0';
                    if (parse_command(line, &command)) {
                        xQueueSend(commands, &command, 0);
                    }
                }
                length = 0;
                discard = 0;
            } else if (!discard && length + 1 < sizeof(line) && ch >= ' ' && ch <= '~') {
                line[length++] = ch;
            } else {
                discard = 1;
            }
        }
        vTaskDelay(1);
    }
}

static void protection_task(void *argument)
{
    (void)argument;
    unsigned int faults = 0;
    unsigned int last_sequence = 0;
    TickType_t last_sample = 0;
    int active = 0;

#ifdef BMS_NTC_AXI
    BmsBench bms = {0, BMS_OFF, BMS_CAPACITY_MAMS / 2};
    Xil_Out32(NTC_GPIO_BASE + 4U, 0U);
    Xil_Out32(NTC_GPIO_BASE + 12U, 0x7fffU);
    Xil_Out32(NTC_GPIO_BASE, 0U);
#endif
    xil_printf("BMS_READY,1\r\n");
    for (;;) {
        Command command;
        const BaseType_t received = xQueueReceive(commands, &command, pdMS_TO_TICKS(100));
        if (active && (xTaskGetTickCount() - last_sample) >= pdMS_TO_TICKS(1000)) {
            active = 0;
            faults |= FAULT_STALE;
#ifdef BMS_NTC_AXI
            bms.state = BMS_FAULT;
            bms.faults |= BMS_STALE;
            Xil_Out32(NTC_GPIO_BASE, 0U);
            xil_printf("BMS_EVENT,%u,%u,%u\r\n", last_sequence, bms.faults, BMS_FAULT);
#endif
            xil_printf("TIMEOUT,%u,%u,0\r\n", last_sequence, faults);
        }
        if (received == pdPASS) {
            if (command.reset) {
                faults = 0;
#ifdef BMS_NTC_AXI
                bms.faults = 0;
                bms.state = BMS_SELF_TEST;
                Xil_Out32(NTC_GPIO_BASE, 0U);
#endif
                active = 0;
                xil_printf("RESET_OK,0,0\r\n");
                continue;
            }

#ifdef BMS_NTC_AXI
            if (command.extended) {
                const TickType_t now = xTaskGetTickCount();
                const unsigned int elapsed = active ?
                    (unsigned int)((now - last_sample) * portTICK_PERIOD_MS) : 0;
                bms.faults |= faults;
                const unsigned int prior_faults = bms.faults;
                const BmsState prior_state = bms.state;
                last_sequence = command.sequence;
                last_sample = now;
                active = 1;
#ifdef BMS_PACK_AXI
                Xil_Out32(NTC_GPIO_BASE, 0U);
                Xil_Out32(CELLS_GPIO_BASE, (unsigned int)command.cell_mv[0] |
                          ((unsigned int)command.cell_mv[1] << 13));
                Xil_Out32(CELLS_GPIO_BASE + 8U, (unsigned int)command.cell_mv[2]);
                Xil_Out32(CURRENT_GPIO_BASE, (unsigned int)command.current_ma & 0x1fffffU);
#endif
                Xil_Out32(NTC_GPIO_BASE, (1U << 22) | command.ntc_uv);
                const unsigned int ntc = Xil_In32(NTC_GPIO_BASE + 8U);
#ifdef BMS_PACK_AXI
                const unsigned int flags = Xil_In32(CURRENT_GPIO_BASE + 8U);
                unsigned int sample_faults = flags & 0x3fU;
                if (!sample_faults && !(ntc & (1U << 14))) sample_faults = BMS_SENSOR;
                const BmsOutput result = bms_update(&bms, command.cell_mv,
                                                    command.current_ma, sample_faults, elapsed);
#else
                const BmsOutput result = bms_evaluate(&bms, command.cell_mv,
                                                      command.current_ma, ntc, elapsed);
#endif
                faults |= bms.faults;
                if (prior_faults != bms.faults || prior_state != bms.state) {
                    xil_printf("BMS_EVENT,%u,%u,%u\r\n", last_sequence, bms.faults, bms.state);
                }
#ifdef BMS_PACK_AXI
                xil_printf("BMS_RESULT,%u,%u,%u,%u,%u,%u,%u,%u\r\n", last_sequence,
                           bms.faults, bms.state == BMS_RUN ? 1U : 0U,
                           ntc & 0xfffU, bms.state, result.soc_permille, result.balance_mask,
                           (flags >> 6) & 0x3fU);
#else
                xil_printf("BMS_RESULT,%u,%u,%u,%u,%u,%u,%u\r\n", last_sequence,
                           bms.faults, bms.state == BMS_RUN ? 1U : 0U,
                           ntc & 0xfffU, bms.state, result.soc_permille, result.balance_mask);
#endif
                continue;
            }
#endif
            last_sequence = command.sequence;
            last_sample = xTaskGetTickCount();
            active = 1;
            if (command.cell_mv[0] < LOW_CELL_MV ||
                command.cell_mv[1] < LOW_CELL_MV ||
                command.cell_mv[2] < LOW_CELL_MV) {
                faults |= FAULT_LOW_CELL;
            }
            xil_printf("RESULT,%u,%u,%u\r\n", last_sequence, faults,
                       faults == 0 ? 1U : 0U);
        }


    }
}

int main(void)
{
    commands = xQueueCreate(8, sizeof(Command));
    if (commands != NULL &&
        xTaskCreate(protection_task, "protection", 768, NULL, tskIDLE_PRIORITY + 2, NULL) == pdPASS &&
        xTaskCreate(receive_task, "uart_rx", 768, NULL, tskIDLE_PRIORITY + 1, NULL) == pdPASS) {
        vTaskStartScheduler();
    }
    xil_printf("BMS_STARTUP_FAILED\r\n");
    for (;;) {}
}
