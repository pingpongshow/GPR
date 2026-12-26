#include "expansion.h"

#include <string.h>

#include "board.h"
#include "link.h"
#include "refclk.h"
#include "xmem.h"

static gpr_exp_cfg_t s_cfg;
static volatile bool s_sync_pending;
static volatile uint32_t s_sync_in_count, s_sync_out_count, s_sync_in_cnt;

void exp_init(void)
{
    memset(&s_cfg, 0, sizeof(s_cfg));
    xmem_probe();
    if (xmem_jedec_id())
        link_printf("memory add-on: JEDEC %06lx, %lu KB", (unsigned long)xmem_jedec_id(),
                    (unsigned long)xmem_size_kb());
}

static void set_power(bool on)
{
    HAL_GPIO_WritePin(EXP_PWR_EN_PORT, EXP_PWR_EN_PIN, on ? GPIO_PIN_SET : GPIO_PIN_RESET);
}

static void set_sync_in(uint8_t role, bool falling)
{
    HAL_TIM_IC_Stop_IT(&h_tim_sync_in, TIM_CHANNEL_1);
    if (role != GPR_SYNC_FOLLOWER)
        return;
    TIM_IC_InitTypeDef ic = {falling ? TIM_ICPOLARITY_FALLING : TIM_ICPOLARITY_RISING, TIM_ICSELECTION_DIRECTTI,
                             TIM_ICPSC_DIV1, 4};
    HAL_TIM_IC_ConfigChannel(&h_tim_sync_in, &ic, TIM_CHANNEL_1);
    s_sync_pending = false;
    HAL_TIM_IC_Start_IT(&h_tim_sync_in, TIM_CHANNEL_1);
}

bool exp_configure(const gpr_exp_cfg_t *c)
{
    bool ok = true;
    if (c->sync_role > GPR_SYNC_FOLLOWER || c->ref_sel > GPR_REF_EXTERNAL)
        return false;
    if ((c->ref_sel == GPR_REF_EXTERNAL) != refclk_external())
        ok = refclk_select(c->ref_sel == GPR_REF_EXTERNAL);
    s_cfg = *c;
    s_cfg.ref_sel = refclk_external() ? GPR_REF_EXTERNAL : GPR_REF_INTERNAL;
    set_power(c->acc_power != 0);
    set_sync_in(c->sync_role, c->sync_in_falling != 0);
    refclk_set_output(c->clk_out != 0);
    exp_send_status();
    return ok;
}

const gpr_exp_cfg_t *exp_config(void)
{
    return &s_cfg;
}

void exp_send_status(void)
{
    gpr_exp_status_t st;
    memset(&st, 0, sizeof(st));
    st.cfg = s_cfg;
    st.ref_hz = refclk_hz();
    st.ext_measured_hz = refclk_last_measured_hz();
    st.sync_in_count = s_sync_in_count;
    st.sync_out_count = s_sync_out_count;
    st.xmem_jedec_id = xmem_jedec_id();
    st.xmem_size_kb = xmem_size_kb();
    link_send(GPR_MSG_EXP_STATUS, &st, sizeof(st));
}

void exp_sync_out_pulse(void)
{
    if (s_cfg.sync_role != GPR_SYNC_MASTER)
        return;
    /* TIM23 one-pulse: counter from 0, output high between CCR (1 us) and ARR (11 us) */
    __HAL_TIM_SET_COUNTER(&h_tim_sync_out, 0);
    __HAL_TIM_ENABLE(&h_tim_sync_out);
    s_sync_out_count++;
}

void exp_on_sync_in(uint32_t cnt)
{
    s_sync_in_cnt = cnt;
    s_sync_in_count++;
    s_sync_pending = true;
}

bool exp_take_sync_in(void)
{
    if (!s_sync_pending)
        return false;
    s_sync_pending = false;
    return true;
}

uint16_t exp_errors(void)
{
    uint16_t e = 0;
    if (refclk_lost())
        e |= GPR_ERR_REFCLK;
    return e;
}
