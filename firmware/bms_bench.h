#ifndef BMS_BENCH_H
#define BMS_BENCH_H

#include <stdint.h>

enum {
    BMS_LOW = 1, BMS_STALE = 2, BMS_HIGH = 4, BMS_CURRENT = 8,
    BMS_HOT = 16, BMS_SENSOR = 32
};
typedef enum { BMS_OFF, BMS_SELF_TEST, BMS_RUN, BMS_FAULT } BmsState;
#define BMS_CAPACITY_MAMS INT64_C(7200000000) /* 2 Ah bench model */

typedef struct {
    unsigned int faults;
    BmsState state;
    int64_t charge_mams;
} BmsBench;

typedef struct {
    unsigned int soc_permille;
    unsigned int balance_mask;
} BmsOutput;

static inline BmsOutput bms_update(BmsBench *bms, const int cell[3],
                                   int current_ma, unsigned int sample_faults,
                                   unsigned int elapsed_ms)
{
    int minimum = cell[0];
    for (unsigned int i = 1; i < 3; ++i) {
        if (cell[i] < minimum) minimum = cell[i];
    }
    bms->faults |= sample_faults;
    bms->state = bms->faults ? BMS_FAULT : BMS_RUN;

    /* Positive current is discharge. Integrate only across fresh samples. */
    bms->charge_mams -= (int64_t)current_ma * elapsed_ms;
    if (bms->charge_mams < 0) bms->charge_mams = 0;
    if (bms->charge_mams > BMS_CAPACITY_MAMS) bms->charge_mams = BMS_CAPACITY_MAMS;
    BmsOutput output = {(unsigned int)(bms->charge_mams * 1000 / BMS_CAPACITY_MAMS), 0};
    if (bms->state == BMS_RUN && current_ma >= -500 && current_ma <= 0) {
        for (unsigned int i = 0; i < 3; ++i) {
            if (cell[i] >= 3800 && cell[i] - minimum >= 30) output.balance_mask |= 1U << i;
        }
    }
    return output;
}
static inline BmsOutput bms_evaluate(BmsBench *bms, const int cell[3],
                                     int current_ma, unsigned int ntc,
                                     unsigned int elapsed_ms)
{
    unsigned int faults = 0;
    for (unsigned int i = 0; i < 3; ++i) {
        if (cell[i] < 3000) faults |= BMS_LOW;
        if (cell[i] > 4200) faults |= BMS_HIGH;

    }
    if (current_ma > 5000 || current_ma < -3000) faults |= BMS_CURRENT;
    if (ntc & (1U << 12)) faults |= BMS_HOT;
    if (ntc & (1U << 13)) faults |= BMS_SENSOR;
    if (!(ntc & (7U << 12))) faults |= BMS_SENSOR;
    return bms_update(bms, cell, current_ma, faults, elapsed_ms);
}
#endif
