// SPDX-License-Identifier: GPL-2.0-only
/* No PSCI, SAW programming, or cluster collapse on the legacy 32-bit TZ. */
#include <linux/cpuidle.h>
#include <linux/init.h>
#include <linux/of.h>
#include <asm/cpuidle.h>

static struct cpuidle_driver jz02_idle = {
	.name = "jz02-wfi",
	.states[0] = ARM_CPUIDLE_WFI_STATE,
	.state_count = 1,
	.safe_state_index = 0,
};

static int __init jz02_wfi_init(void)
{
	if (!of_machine_is_compatible("openstick,jz02-v10"))
		return 0;
	return cpuidle_register(&jz02_idle, NULL);
}
late_initcall(jz02_wfi_init);
