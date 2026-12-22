/* SPDX-License-Identifier: GPL-2.0 */
#ifndef _KERNEL_SCHED_CASS_RT_H
#define _KERNEL_SCHED_CASS_RT_H

int cass_select_task_rq_rt(struct task_struct *p, int prev_cpu, int sd_flag,
			   int wake_flags, int sibling_count_hint);
#define select_task_rq_rt cass_select_task_rq_rt

#endif
