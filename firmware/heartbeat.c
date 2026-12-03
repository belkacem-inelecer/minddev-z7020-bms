#include "FreeRTOS.h"
#include "task.h"
#include "xil_printf.h"

static void heartbeat(void *argument)
{
    (void)argument;
    TickType_t wake = xTaskGetTickCount();
    unsigned int sequence = 0;
    for (;;) {
        xil_printf("BMS_HEARTBEAT,%u\r\n", sequence++);
        vTaskDelayUntil(&wake, pdMS_TO_TICKS(1000));
    }
}

int main(void)
{
    if (xTaskCreate(heartbeat, "heartbeat", 512, NULL, tskIDLE_PRIORITY + 1,
                    NULL) == pdPASS) {
        vTaskStartScheduler();
    }
    xil_printf("BMS_STARTUP_FAILED\r\n");
    for (;;) {}
}
