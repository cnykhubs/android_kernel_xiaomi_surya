/* SPDX-License-Identifier: GPL-2.0 */
#ifndef _LINUX_SIMPLE_LMK_H
#define _LINUX_SIMPLE_LMK_H

struct mm_struct;

#ifdef CONFIG_ANDROID_SIMPLE_LMK
void simple_lmk_mm_freed(struct mm_struct *mm);
#else
static inline void simple_lmk_mm_freed(struct mm_struct *mm) { }
#endif

#endif /* _LINUX_SIMPLE_LMK_H */
