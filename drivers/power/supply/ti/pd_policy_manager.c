
#define pr_fmt(fmt)	"[USBPD-PM]: %s: " fmt, __func__

#include <linux/module.h>
#include <linux/kernel.h>
#include <linux/string.h>
#include <linux/power_supply.h>
#include <linux/delay.h>
#include <linux/slab.h>
#include <linux/workqueue.h>
#include <linux/usb/usbpd.h>
#include <linux/init.h>
#include <linux/slab.h>
#include <linux/of.h>
#include <linux/device.h>
#include <linux/delay.h>
#include <linux/workqueue.h>
#include <linux/device.h>
#include <linux/wait.h>
#include <linux/types.h>
#include <linux/of.h>
#include <linux/of_address.h>
#include <linux/of_device.h>
#include <linux/platform_device.h>
#include <linux/poll.h>
#include <linux/pmic-voter.h>

#include "pd_policy_manager.h"
#include "bq2597x_status.h"

#define PD_SRC_PDO_TYPE_FIXED		0
#define PD_SRC_PDO_TYPE_BATTERY		1
#define PD_SRC_PDO_TYPE_VARIABLE	2
#define PD_SRC_PDO_TYPE_AUGMENTED	3

#define BATT_MAX_CHG_VOLT		4450
#define BATT_FAST_CHG_CURR		6000
#define	BUS_OVP_THRESHOLD		12000
#define	BUS_OVP_ALARM_THRESHOLD		9500

#define BATT_WARM_CHG_VOLT		4100

#define BUS_VOLT_INIT_UP		400

#define BAT_VOLT_LOOP_LMT		BATT_MAX_CHG_VOLT
#define BAT_CURR_LOOP_LMT		BATT_FAST_CHG_CURR
#define BUS_VOLT_LOOP_LMT		BUS_OVP_THRESHOLD

#define PM_WORK_RUN_INTERVAL		100
#define PM_IDLE_WAIT_MS		1000
#define PM_THERMAL_WAIT_MS		3000
#define FC2_BUSY_RETRIES		3
#define FC2_TUNE_RETRIES		30
#define FC2_SETTLE_SAMPLES		2
#define FC2_VBUS_LOW_MV			50
#define FC2_VBUS_HIGH_MV		200

enum {
	PM_ALGO_RET_OK,
	PM_ALGO_RET_THERM_FAULT,
	PM_ALGO_RET_OTHER_FAULT,
	PM_ALGO_RET_CHG_DISABLED,
	PM_ALGO_RET_TAPER_DONE,
};

static struct pdpm_config pm_config = {
	.bat_volt_lp_lmt		= BAT_VOLT_LOOP_LMT,
	.bat_curr_lp_lmt		= BAT_CURR_LOOP_LMT + 1000,
	.bus_volt_lp_lmt		= BUS_VOLT_LOOP_LMT,
	.bus_curr_lp_lmt		= BAT_CURR_LOOP_LMT >> 1,
	.bus_curr_compensate	= 0,

	.fc2_taper_current		= 2300,
	.fc2_steps			= 1,

	.min_adapter_volt_required	= 10000,
	.min_adapter_curr_required	= 2000,

	.min_vbat_for_cp		= 3000,

	.cp_sec_enable			= false,
	.fc2_disable_sw			= true,
};

static int fc2_taper_timer;
static int cool_warm_overcharge_timer;
static int ibus_lmt_change_timer;


static void usbpd_check_usb_psy(struct usbpd_pm *pdpm)
{
	if (!pdpm->usb_psy) {
		pdpm->usb_psy = power_supply_get_by_name("usb");
		if (!pdpm->usb_psy)
			pr_err("usb psy not found!\n");
	}
}

static void usbpd_check_batt_psy(struct usbpd_pm *pdpm)
{
	if (!pdpm->sw_psy) {
		pdpm->sw_psy = power_supply_get_by_name("battery");
		if (!pdpm->sw_psy)
			pr_err("batt psy not found!\n");
	}
}

static void usbpd_check_bms_psy(struct usbpd_pm *pdpm)
{
	if (!pdpm->bms_psy) {
		pdpm->bms_psy = power_supply_get_by_name("bms");
		if (!pdpm->bms_psy)
			pr_err("bms psy not found!\n");
	}
}

/* get thermal level from battery power supply property */
static int pd_get_batt_current_thermal_level(struct usbpd_pm *pdpm, int *level)
{
	union power_supply_propval pval = {0,};
	int rc = 0;

	usbpd_check_batt_psy(pdpm);

	if (!pdpm->sw_psy)
		return -ENODEV;

	rc = power_supply_get_property(pdpm->sw_psy,
				POWER_SUPPLY_PROP_CHARGE_CONTROL_LIMIT, &pval);
	if (rc < 0) {
		pr_err_ratelimited("Cannot read thermal level: %d\n", rc);
		return rc;
	}

	pr_debug("pval.intval: %d\n", pval.intval);

	*level = pval.intval;
	return rc;
}

/* determine whether to disable cp according to jeita status */
static bool pd_disable_cp_by_jeita_status(struct usbpd_pm *pdpm)
{
	union power_supply_propval pval = {0,};
	int batt_temp = 0, bq_input_suspend = 0;
	int rc;

	usbpd_check_batt_psy(pdpm);

	if (!pdpm->sw_psy)
		return true;

	rc = power_supply_get_property(pdpm->sw_psy,
				POWER_SUPPLY_PROP_BQ_INPUT_SUSPEND, &pval);

	if (rc)
		return true;
	bq_input_suspend = !!pval.intval;

	if (!pdpm->bms_psy)
		return true;

	rc = power_supply_get_property(pdpm->bms_psy,
				POWER_SUPPLY_PROP_TEMP, &pval);
	if (rc < 0) {
		pr_info("Couldn't get batt temp prop:%d\n", rc);
		return true;
	}

	batt_temp = pval.intval;
	pr_debug("batt_temp: %d\n", batt_temp);
	if (bq_input_suspend) {
		return true;
	} else {
		if (batt_temp >= JEITA_WARM_THR && !pdpm->jeita_triggered) {
			pr_err("jeita upper limit reached, batt_temp:%d\n", batt_temp);
			pdpm->jeita_triggered = true;
			return true;
		} else if (batt_temp <= JEITA_COOL_NOT_ALLOW_CP_THR && !pdpm->jeita_triggered) {
			pr_err("jeita lower limit reached, batt_temp:%d\n", batt_temp);
			pdpm->jeita_triggered = true;
			return true;
		} else if (pdpm->bq_cool_warm_done) {
			if (((pdpm->cp.vbat_volt < (pm_config.bat_volt_lp_lmt - 100)) && (batt_temp <= COOL_HYS_THRESHOLDS)) ||
			((pdpm->cp.vbat_volt < (BATT_WARM_CHG_VOLT - 100)) && (batt_temp >= WARM_HYS_THRESHOLDS)) ||
			((batt_temp < WARM_HYS_THRESHOLDS) && (batt_temp > COOL_HYS_THRESHOLDS))) {
				pr_err("after cool and warm state recharge, batt_temp:%d,vbat_volt=%d,bat_volt_lp_lmt=%d,bq_cool_warm_done=%d\n",
                                          batt_temp,pdpm->cp.vbat_volt,pm_config.bat_volt_lp_lmt,pdpm->bq_cool_warm_done);
				pdpm->bq_cool_warm_done = false;
				return false;
			} else {
				return true;
			}

		} else if ((batt_temp <= (JEITA_WARM_THR - JEITA_HYSTERESIS))
				&& (batt_temp >= (JEITA_COOL_NOT_ALLOW_CP_THR + JEITA_HYSTERESIS))
				&& pdpm->jeita_triggered) {
			pr_err("jeita returned to normal, batt_temp:%d\n", batt_temp);
			pdpm->jeita_triggered = false;
			return false;
		} else {
			return pdpm->jeita_triggered;
		}
	}
}

static bool is_cool_charge(struct usbpd_pm *pdpm)
{
	union power_supply_propval pval = {0,};
	int batt_temp = 0;
	int rc;

	if (!pdpm->bms_psy)
		return false;

	rc = power_supply_get_property(pdpm->bms_psy,
				POWER_SUPPLY_PROP_TEMP, &pval);
	if (rc < 0) {
		pr_info("Couldn't get batt temp prop:%d\n", rc);
		return false;
	}
	batt_temp = pval.intval;

	pr_debug("batt_temp: %d\n", batt_temp);
	if (batt_temp < (COOL_HYS_THRESHOLDS - 30))
		return true;
	return false;
}

static bool is_warm_charge(struct usbpd_pm *pdpm)
{
	union power_supply_propval pval = {0,};
	int batt_temp = 0;
	int rc;

	if (!pdpm->bms_psy)
		return false;

	rc = power_supply_get_property(pdpm->bms_psy,
				POWER_SUPPLY_PROP_TEMP, &pval);
	if (rc < 0) {
		pr_info("Couldn't get batt temp prop:%d\n", rc);
		return false;
	}
	batt_temp = pval.intval;

	pr_debug("batt_temp: %d\n", batt_temp);
	if (batt_temp > (WARM_HYS_THRESHOLDS + 30))
		return true;
	return false;
}

static void usbpd_check_cp_psy(struct usbpd_pm *pdpm)
{
	if (!pdpm->cp_psy) {
		if (pm_config.cp_sec_enable)
			pdpm->cp_psy = power_supply_get_by_name("bq2597x-master");
		else
			pdpm->cp_psy = power_supply_get_by_name("bq2597x-standalone");
		if (!pdpm->cp_psy)
			pr_err("cp_psy not found\n");
	}
}

static void usbpd_check_cp_sec_psy(struct usbpd_pm *pdpm)
{
	if (!pdpm->cp_sec_psy) {
		pdpm->cp_sec_psy = power_supply_get_by_name("bq2597x-slave");
		if (!pdpm->cp_sec_psy)
			pr_err("cp_sec_psy not found\n");
	}
}

static int usbpd_get_effective_fcc_val(struct usbpd_pm *pdpm)
{
	int effective_fcc_val = 0;

	if (!pdpm->fcc_votable)
		pdpm->fcc_votable = find_votable("FCC");

	if (!pdpm->fcc_votable)
		return -EINVAL;

	effective_fcc_val = get_effective_result(pdpm->fcc_votable);
	effective_fcc_val = effective_fcc_val / 1000;
	pr_debug("effective_fcc_val: %d\n", effective_fcc_val);
	return effective_fcc_val;
}

static void usbpd_pm_update_cp_status(struct usbpd_pm *pdpm)
{
	int ret;
	union power_supply_propval val = {0,};

	pdpm->cp_valid = false;
	usbpd_check_cp_psy(pdpm);

	if (!pdpm->cp_psy)
		return;

	ret = power_supply_get_property(pdpm->cp_psy,
			POWER_SUPPLY_PROP_TI_BATTERY_VOLTAGE, &val);
	if (ret)
		return;
	pdpm->cp.vbat_volt = val.intval;

	ret = power_supply_get_property(pdpm->cp_psy,
			POWER_SUPPLY_PROP_TI_BUS_VOLTAGE, &val);
	if (ret)
		return;
	pdpm->cp.vbus_volt = val.intval;

	ret = power_supply_get_property(pdpm->cp_psy,
			POWER_SUPPLY_PROP_TI_BUS_CURRENT, &val);
	if (ret)
		return;
	pdpm->cp.ibus_curr = val.intval;

	ret = power_supply_get_property(pdpm->cp_psy,
			POWER_SUPPLY_PROP_TI_BUS_TEMPERATURE, &val);
	if (!ret)
		pdpm->cp.bus_temp = val.intval;

	ret = power_supply_get_property(pdpm->cp_psy,
			POWER_SUPPLY_PROP_TI_BATTERY_TEMPERATURE, &val);
	if (!ret)
		pdpm->cp.bat_temp = val.intval;

	ret = power_supply_get_property(pdpm->cp_psy,
			POWER_SUPPLY_PROP_TI_DIE_TEMPERATURE, &val);
	if (!ret)
		pdpm->cp.die_temp = val.intval;

	ret = power_supply_get_property(pdpm->cp_psy,
			POWER_SUPPLY_PROP_TI_BATTERY_PRESENT, &val);
	if (!ret)
		pdpm->cp.batt_pres = val.intval;

	ret = power_supply_get_property(pdpm->cp_psy,
			POWER_SUPPLY_PROP_TI_VBUS_PRESENT, &val);
	if (!ret)
		pdpm->cp.vbus_pres = val.intval;

	usbpd_check_bms_psy(pdpm);
	if (pdpm->bms_psy) {
		ret = power_supply_get_property(pdpm->bms_psy,
				POWER_SUPPLY_PROP_CURRENT_NOW, &val);
		if (ret)
			return;
		pdpm->cp.ibat_curr = -(val.intval / 1000);
		ret = power_supply_get_property(pdpm->bms_psy,
				POWER_SUPPLY_PROP_FASTCHARGE_MODE, &val);
		if (!ret) {
			if (val.intval)
				pm_config.bat_volt_lp_lmt = pdpm->ffc_bat_volt_max;
			else
				pm_config.bat_volt_lp_lmt = pdpm->bat_volt_max;
		}
	}

	ret = power_supply_get_property(pdpm->cp_psy,
			POWER_SUPPLY_PROP_CHARGING_ENABLED, &val);
	if (ret)
		return;
	pdpm->cp.charge_enabled = val.intval;

	ret = power_supply_get_property(pdpm->cp_psy,
			POWER_SUPPLY_PROP_TI_ALARM_STATUS, &val);
	if (!ret) {
		pdpm->cp.bat_ovp_alarm = !!(val.intval & BAT_OVP_ALARM_MASK);
		pdpm->cp.bat_ocp_alarm = !!(val.intval & BAT_OCP_ALARM_MASK);
		pdpm->cp.bus_ovp_alarm = !!(val.intval & BUS_OVP_ALARM_MASK);
		pdpm->cp.bus_ocp_alarm = !!(val.intval & BUS_OCP_ALARM_MASK);
		pdpm->cp.bat_ucp_alarm = !!(val.intval & BAT_UCP_ALARM_MASK);
		pdpm->cp.bat_therm_alarm = !!(val.intval & BAT_THERM_ALARM_MASK);
		pdpm->cp.bus_therm_alarm = !!(val.intval & BUS_THERM_ALARM_MASK);
		pdpm->cp.die_therm_alarm = !!(val.intval & DIE_THERM_ALARM_MASK);
	}

	ret = power_supply_get_property(pdpm->cp_psy,
			POWER_SUPPLY_PROP_TI_FAULT_STATUS, &val);
	if (!ret) {
		pdpm->cp_valid = true;
		pdpm->cp.conv_ocp = !!(val.intval & TI_FAULT_CONV_OCP);
		pdpm->cp.bat_ovp_fault = !!(val.intval & BAT_OVP_FAULT_MASK);
		pdpm->cp.bat_ocp_fault = !!(val.intval & BAT_OCP_FAULT_MASK);
		pdpm->cp.bus_ovp_fault = !!(val.intval & BUS_OVP_FAULT_MASK);
		pdpm->cp.bus_ocp_fault = !!(val.intval & BUS_OCP_FAULT_MASK);
		pdpm->cp.bat_therm_fault = !!(val.intval & BAT_THERM_FAULT_MASK);
		pdpm->cp.bus_therm_fault = !!(val.intval & BUS_THERM_FAULT_MASK);
		pdpm->cp.die_therm_fault = !!(val.intval & DIE_THERM_FAULT_MASK);
	}

	ret = power_supply_get_property(pdpm->cp_psy,
			POWER_SUPPLY_PROP_TI_REG_STATUS, &val);
	if (!ret) {
		pdpm->cp.vbat_reg = !!(val.intval & VBAT_REG_STATUS_MASK);
		pdpm->cp.ibat_reg = !!(val.intval & IBAT_REG_STATUS_MASK);
	}
}

static void usbpd_pm_update_cp_sec_status(struct usbpd_pm *pdpm)
{
	int ret;
	union power_supply_propval val = {0,};

	if (!pm_config.cp_sec_enable)
		return;

	usbpd_check_cp_sec_psy(pdpm);

	if (!pdpm->cp_sec_psy)
		return;

	ret = power_supply_get_property(pdpm->cp_sec_psy,
			POWER_SUPPLY_PROP_TI_BUS_CURRENT, &val);
	if (!ret)
		pdpm->cp_sec.ibus_curr = val.intval;

	ret = power_supply_get_property(pdpm->cp_sec_psy,
			POWER_SUPPLY_PROP_CHARGING_ENABLED, &val);
	if (!ret)
		pdpm->cp_sec.charge_enabled = val.intval;
}

static int usbpd_pm_enable_cp(struct usbpd_pm *pdpm, bool enable)
{
	int ret;
	union power_supply_propval val = {0,};

	usbpd_check_cp_psy(pdpm);

	if (!pdpm->cp_psy)
		return -ENODEV;

	val.intval = enable;
	ret = power_supply_set_property(pdpm->cp_psy,
			POWER_SUPPLY_PROP_CHARGING_ENABLED, &val);

	return ret;
}

static int usbpd_pm_enable_cp_sec(struct usbpd_pm *pdpm, bool enable)
{
	int ret;
	union power_supply_propval val = {0,};

	usbpd_check_cp_sec_psy(pdpm);

	if (!pdpm->cp_sec_psy)
		return -ENODEV;

	val.intval = enable;
	ret = power_supply_set_property(pdpm->cp_sec_psy,
			POWER_SUPPLY_PROP_CHARGING_ENABLED, &val);

	return ret;
}

static int usbpd_pm_check_cp_enabled(struct usbpd_pm *pdpm)
{
	int ret;
	union power_supply_propval val = {0,};

	usbpd_check_cp_psy(pdpm);

	if (!pdpm->cp_psy)
		return -ENODEV;

	ret = power_supply_get_property(pdpm->cp_psy,
			POWER_SUPPLY_PROP_CHARGING_ENABLED, &val);
	if (!ret)
		pdpm->cp.charge_enabled = !!val.intval;

	pr_debug("pdpm->cp.charge_enabled:%d\n", pdpm->cp.charge_enabled);

	return ret;
}

static int usbpd_pm_check_cp_sec_enabled(struct usbpd_pm *pdpm)
{
	int ret;
	union power_supply_propval val = {0,};

	usbpd_check_cp_sec_psy(pdpm);

	if (!pdpm->cp_sec_psy)
		return -ENODEV;

	ret = power_supply_get_property(pdpm->cp_sec_psy,
			POWER_SUPPLY_PROP_CHARGING_ENABLED, &val);
	if (!ret)
		pdpm->cp_sec.charge_enabled = !!val.intval;
	pr_info("pdpm->cp_sec.charge_enabled:%d\n", pdpm->cp_sec.charge_enabled);
	return ret;
}

static int usbpd_pm_enable_sw(struct usbpd_pm *pdpm, bool enable)
{
	int ret;
	union power_supply_propval val = {0,};

	if (!pdpm->sw_psy) {
		pdpm->sw_psy = power_supply_get_by_name("battery");
		if (!pdpm->sw_psy) {
			return -ENODEV;
		}
	}

	val.intval = enable;
	ret = power_supply_set_property(pdpm->sw_psy,
			POWER_SUPPLY_PROP_BATTERY_CHARGING_ENABLED, &val);

	return ret;
}

static int usbpd_pm_limit_sw(struct usbpd_pm *pdpm, bool enable)
{
	int ret;
	union power_supply_propval val = {0,};

	if (!pdpm->sw_psy) {
		pdpm->sw_psy = power_supply_get_by_name("battery");
		if (!pdpm->sw_psy) {
			return -ENODEV;
		}
	}

	val.intval = enable;
	ret = power_supply_set_property(pdpm->sw_psy,
			POWER_SUPPLY_PROP_BATTERY_CHARGING_LIMITED, &val);

	return ret;
}

static int usbpd_pm_check_sw_limited(struct usbpd_pm *pdpm)
{
	int ret;
	union power_supply_propval val = {0,};

	if (!pdpm->sw_psy) {
		pdpm->sw_psy = power_supply_get_by_name("battery");
		if (!pdpm->sw_psy) {
			return -ENODEV;
		}
	}

	ret = power_supply_get_property(pdpm->sw_psy,
			POWER_SUPPLY_PROP_BATTERY_CHARGING_LIMITED, &val);
	if (!ret)
		pdpm->sw.charge_limited = !!val.intval;

	return ret;
}

static int usbpd_pm_check_sw_enabled(struct usbpd_pm *pdpm)
{
	int ret;
	union power_supply_propval val = {0,};

	if (!pdpm->sw_psy) {
		pdpm->sw_psy = power_supply_get_by_name("battery");
		if (!pdpm->sw_psy) {
			return -ENODEV;
		}
	}

	ret = power_supply_get_property(pdpm->sw_psy,
			POWER_SUPPLY_PROP_BATTERY_CHARGING_ENABLED, &val);
	if (!ret)
		pdpm->sw.charge_enabled = !!val.intval;

	return ret;
}

static void usbpd_pm_update_sw_status(struct usbpd_pm *pdpm)
{
	usbpd_pm_check_sw_enabled(pdpm);
	usbpd_pm_check_sw_limited(pdpm);
}

static void usbpd_pm_evaluate_src_caps(struct usbpd_pm *pdpm)
{
	int ret;
	int i;

	if (!pdpm->pd) {
		pdpm->pd = smb_get_usbpd();
		if (!pdpm->pd) {
			pr_err("couldn't get usbpd device\n");
			return;
		}
	}

	ret = usbpd_fetch_pdo(pdpm->pd, pdpm->pdo);
	if (ret) {
		pr_err("Failed to fetch pdo info\n");
		return;
	}

	pdpm->apdo_max_volt = pm_config.min_adapter_volt_required;
	pdpm->apdo_max_curr = pm_config.min_adapter_curr_required;

	for (i = 0; i < PDO_MAX_NUM; i++) {
		if (pdpm->pdo[i].type == PD_SRC_PDO_TYPE_AUGMENTED
			&& pdpm->pdo[i].pps && pdpm->pdo[i].pos) {
			if (pdpm->pdo[i].max_volt_mv >= pdpm->apdo_max_volt
					&& pdpm->pdo[i].curr_ma >= pdpm->apdo_max_curr) {
				pdpm->apdo_max_volt = pdpm->pdo[i].max_volt_mv;
				pdpm->apdo_max_curr = pdpm->pdo[i].curr_ma;
				pdpm->apdo_selected_pdo = pdpm->pdo[i].pos;
				pdpm->pps_supported = true;
			}
		}
	}

	if (pdpm->pps_supported) {
		pr_info("PPS supported, preferred APDO pos:%d, max volt:%d, current:%d\n",
				pdpm->apdo_selected_pdo,
				pdpm->apdo_max_volt,
				pdpm->apdo_max_curr);
		if (pdpm->apdo_max_curr <= LOW_POWER_PPS_CURR_THR)
			pdpm->apdo_max_curr = XIAOMI_LOW_POWER_PPS_CURR_MAX;
	} else {
		pr_info("Not qualified PPS adapter\n");
	}
}

static void usbpd_update_pps_status(struct usbpd_pm *pdpm)
{
	int ret;
	u32 status;

	/* we will use it later, to do */
	return;

	ret = usbpd_get_pps_status(pdpm->pd, &status);

	if (!ret) {
		pr_info("get_pps_status: status_db :0x%x\n", status);
		/*TODO: check byte order to insure data integrity*/
		pdpm->adapter_voltage = (status & 0xFFFF) * 20;
		pdpm->adapter_current = ((status >> 16) & 0xFF) * 50;
		pdpm->adapter_ptf = ((status >> 24) & 0x06) >> 1;
		pdpm->adapter_omf = !!((status >> 24) & 0x08);
		pr_info("adapter_volt:%d, adapter_current:%d\n",
				pdpm->adapter_voltage, pdpm->adapter_current);
		pr_info("pdpm->adapter_ptf:%d, pdpm->adapter_omf:%d\n",
				pdpm->adapter_ptf, pdpm->adapter_omf);
	}
}

#define TAPER_TIMEOUT	(5000 / PM_WORK_RUN_INTERVAL)
#define IBUS_CHANGE_TIMEOUT  (500 / PM_WORK_RUN_INTERVAL)
static int usbpd_pm_fc2_charge_algo(struct usbpd_pm *pdpm, int *target_mv)
{
	int steps;
	int sw_ctrl_steps = 0;
	int hw_ctrl_steps = 0;
	int step_vbat = 0;
	int step_ibus = 0;
	int step_ibat = 0;
	int step_bat_reg = 0;
	int ibus_total = 0;
	int effective_fcc_val = 0;
	int effective_fcc_taper = 0;
	int thermal_level = 0;
	static int curr_fcc_limit, curr_ibus_limit;

	static int ibus_limit;

	//usbpd_set_new_fcc_voter(pdpm);

	effective_fcc_val = usbpd_get_effective_fcc_val(pdpm);

	if (effective_fcc_val > 0) {
		curr_fcc_limit = min(pm_config.bat_curr_lp_lmt, effective_fcc_val);
		curr_ibus_limit = curr_fcc_limit >> 1;
		/*
		 * bq25970 alone compensate 100mA,  bq25970 master ans slave  compensate 300mA,
		 * for target curr_ibus_limit for bq adc accurancy is below standard and power suuply system current
		 */
		//curr_ibus_limit += pm_config.bus_curr_compensate;
		curr_ibus_limit += 200;
		curr_ibus_limit = min(curr_ibus_limit, pm_config.bus_curr_lp_lmt);
		curr_ibus_limit = min(curr_ibus_limit, pdpm->apdo_max_curr);
		pr_debug("curr_ibus_limit:%d\n", curr_ibus_limit);
	}

	ibus_limit = curr_ibus_limit;
	/* reduce bus current in cv loop */
	if (pdpm->cp.vbat_volt > pm_config.bat_volt_lp_lmt - BQ_TAPER_HYS_MV) {
		if (ibus_lmt_change_timer++ > IBUS_CHANGE_TIMEOUT) {
			ibus_lmt_change_timer = 0;
			ibus_limit = curr_ibus_limit - 100;
			effective_fcc_taper = usbpd_get_effective_fcc_val(pdpm);
			effective_fcc_taper -= BQ_TAPER_DECREASE_STEP_MA;
			pr_err("bq set taper fcc to: %d mA\n", effective_fcc_taper);
			if (pdpm->fcc_votable)
				vote(pdpm->fcc_votable, BQ_TAPER_FCC_VOTER,
					true, effective_fcc_taper * 1000);
		}
	} else if (pdpm->cp.vbat_volt < pm_config.bat_volt_lp_lmt - 250) {
		ibus_limit = curr_ibus_limit;
		ibus_lmt_change_timer = 0;
	} else {
		ibus_lmt_change_timer = 0;
	}

	/* battery voltage loop*/
	if (pdpm->cp.vbat_volt > pm_config.bat_volt_lp_lmt)
		step_vbat = -pm_config.fc2_steps;
	else if (pdpm->cp.vbat_volt < pm_config.bat_volt_lp_lmt - 10)
		step_vbat = pm_config.fc2_steps;;

	/* battery charge current loop*/
	if (pdpm->cp.ibat_curr < (curr_fcc_limit - 90))
		step_ibat = pm_config.fc2_steps;
	else if (pdpm->cp.ibat_curr > (curr_fcc_limit))
		step_ibat = -pm_config.fc2_steps;

	/* bus current loop*/
	ibus_total = pdpm->cp.ibus_curr;

	if (pm_config.cp_sec_enable)
		ibus_total += pdpm->cp_sec.ibus_curr;

	pr_info("ibus_limit:%d ibus:%d vbus:%d ibat:%d vbat:%d\n",
			ibus_limit, ibus_total, pdpm->cp.vbus_volt, pdpm->cp.ibat_curr, pdpm->cp.vbat_volt);

	if (ibus_total < ibus_limit - 50)
		step_ibus = pm_config.fc2_steps;
	else if (ibus_total > ibus_limit)
		step_ibus = -pm_config.fc2_steps;

	pr_debug("pdpm->cp.vbat_reg:%d, pdpm->cp.ibat_reg:%d\n",
			pdpm->cp.vbat_reg, pdpm->cp.ibat_reg);
	/* hardware regulation loop*/
	if (pdpm->cp.vbat_reg) /*|| pdpm->cp.ibat_reg*/
		step_bat_reg = 3 * (-pm_config.fc2_steps);
	else
		step_bat_reg = pm_config.fc2_steps;

	pr_debug("step_bat_reg:%d\n", step_bat_reg);
	sw_ctrl_steps = min(min(step_vbat, step_ibus), step_ibat);
	sw_ctrl_steps = min(sw_ctrl_steps, step_bat_reg);

	/* hardware alarm loop */
	if (pdpm->cp.bus_ocp_alarm || pdpm->cp.bus_ovp_alarm)
		hw_ctrl_steps = -pm_config.fc2_steps;
	else
		hw_ctrl_steps = pm_config.fc2_steps;
	pr_debug("hw_ctrl_steps:%d\n", hw_ctrl_steps);
	/* A hardware trip is not a temporary thermal policy hold. */
	if (pdpm->cp.bat_therm_fault)
		return PM_ALGO_RET_THERM_FAULT;
	if (pdpm->cp.conv_ocp || pdpm->cp.bat_ocp_fault ||
	    pdpm->cp.bus_ocp_fault || pdpm->cp.bat_ovp_fault ||
	    pdpm->cp.bus_ovp_fault || pdpm->cp.bus_therm_fault ||
	    pdpm->cp.die_therm_fault || !pdpm->cp.charge_enabled ||
	    (pm_config.cp_sec_enable && !pdpm->cp_sec.charge_enabled)) {
		pr_warn("FC2 fault: conv_ocp=%d pump=%d vbus=%d ibus=%d\n",
			pdpm->cp.conv_ocp, pdpm->cp.charge_enabled,
			pdpm->cp.vbus_volt, pdpm->cp.ibus_curr);
		return PM_ALGO_RET_OTHER_FAULT;
	}

	if (pd_get_batt_current_thermal_level(pdpm, &thermal_level))
		return PM_ALGO_RET_OTHER_FAULT;
	pdpm->is_temp_out_fc2_range = pd_disable_cp_by_jeita_status(pdpm);
	if (thermal_level >= MAX_THERMAL_LEVEL || pdpm->is_temp_out_fc2_range)
		return PM_ALGO_RET_CHG_DISABLED;

	/*check overcharge when it is cool*/
	if ((pdpm->cp.vbat_volt > pm_config.bat_volt_lp_lmt && is_cool_charge(pdpm))
        || (pdpm->cp.vbat_volt > BATT_WARM_CHG_VOLT && is_warm_charge(pdpm))) {
		if (cool_warm_overcharge_timer++ > TAPER_TIMEOUT) {
			pr_info("cool warm overcharge\n");
			cool_warm_overcharge_timer = 0;
			pdpm->bq_cool_warm_done = true;
			return PM_ALGO_RET_CHG_DISABLED;
			}
	} else {
		cool_warm_overcharge_timer = 0;
	}

	/* charge pump taper charge */
	if (pdpm->cp.vbat_volt > pm_config.bat_volt_lp_lmt - TAPER_VOL_HYS
			&& pdpm->cp.ibat_curr < pm_config.fc2_taper_current) {
		if (fc2_taper_timer++ > TAPER_TIMEOUT) {
			pr_info("charge pump taper charging done\n");
			fc2_taper_timer = 0;
			return PM_ALGO_RET_TAPER_DONE;
		}
	} else {
		fc2_taper_timer = 0;
	}

	/*TODO: customer can add hook here to check system level
	 * thermal mitigation*/

	steps = min(sw_ctrl_steps, hw_ctrl_steps);
	pr_debug("steps: %d, sw_ctrl_steps:%d, hw_ctrl_steps:%d\n", steps, sw_ctrl_steps, hw_ctrl_steps);
	*target_mv = min(pdpm->request_voltage + steps * STEP_MV,
			 pdpm->apdo_max_volt);
	if (pdpm->apdo_max_volt == PPS_VOL_MAX)
		*target_mv = min(*target_mv, PPS_VOL_MAX - PPS_VOL_HYS);

	return PM_ALGO_RET_OK;
}

static const unsigned char *pm_str[] = {
	"PD_PM_STATE_ENTRY",
	"PD_PM_STATE_FC2_ENTRY",
	"PD_PM_STATE_FC2_ENTRY_1",
	"PD_PM_STATE_FC2_ENTRY_2",
	"PD_PM_STATE_FC2_ENTRY_3",
	"PD_PM_STATE_FC2_TUNE",
	"PD_PM_STATE_FC2_EXIT",
};

static void usbpd_pm_move_state(struct usbpd_pm *pdpm, enum pm_state state)
{
#if 1
	pr_info("state change:%s -> %s\n",
		pm_str[pdpm->state], pm_str[state]);
#endif
	pdpm->state = state;
}

static int usbpd_pm_request_idle(struct usbpd_pm *pdpm)
{
	int ua = min(pdpm->apdo_max_curr, 2300) * 1000;

	return usbpd_select_idle_pdo(pdpm->pd, pdpm->apdo_selected_pdo, ua);
}

/* Commit a voltage step only after the source accepts the request. */
static int usbpd_pm_request_fc2(struct usbpd_pm *pdpm, int mv)
{
	int ret;

	mv = rounddown(mv, STEP_MV);
	if (mv <= 0 || mv > pdpm->apdo_max_volt ||
	    mv > pm_config.bus_volt_lp_lmt)
		ret = -ERANGE;
	else
		ret = usbpd_select_pdo(pdpm->pd, pdpm->apdo_selected_pdo,
				       mv * 1000, pdpm->request_current * 1000);
	if (ret == -EBUSY && pdpm->pps_busy < FC2_BUSY_RETRIES) {
		pdpm->pps_busy++;
		return ret;
	}

	pdpm->pps_busy = 0;
	if (ret) {
		pr_warn("FC2 PPS failed: pos=%d mv=%d ma=%d rc=%d\n",
			pdpm->apdo_selected_pdo, mv, pdpm->request_current, ret);
		usbpd_pm_move_state(pdpm, PD_PM_STATE_FC2_EXIT);
	} else {
		pdpm->request_voltage = mv;
	}
	return ret;
}

static unsigned int usbpd_pm_sm(struct usbpd_pm *pdpm)
{
	int ret, target_mv;
	int effective_fcc_val = 0;
	int thermal_level = 0;

	if (!pdpm->cp_valid && pdpm->state != PD_PM_STATE_FC2_EXIT) {
		if (pdpm->state == PD_PM_STATE_ENTRY)
			return PM_IDLE_WAIT_MS;
		pr_warn("FC2: charge pump telemetry unavailable\n");
		usbpd_pm_move_state(pdpm, PD_PM_STATE_FC2_EXIT);
	}

	switch (pdpm->state) {
	case PD_PM_STATE_ENTRY:
		pdpm->stop_sw = false;
		pdpm->recover = false;

		ret = pd_get_batt_current_thermal_level(pdpm, &thermal_level);
		if (ret < 0)
			return PM_WORK_RUN_INTERVAL;
		pdpm->is_temp_out_fc2_range = pd_disable_cp_by_jeita_status(pdpm);

		if (pdpm->cp.vbat_volt < pm_config.min_vbat_for_cp) {
			ret = usbpd_pm_request_idle(pdpm);
			if (ret != -EBUSY)
				return PM_IDLE_WAIT_MS;
		} else if (pdpm->cp.vbat_volt > pm_config.bat_volt_lp_lmt - 50) {
			pr_info("batt_volt %d is too high for cp,\
					charging with switch charger\n",
					pdpm->cp.vbat_volt);
			usbpd_pm_move_state(pdpm, PD_PM_STATE_FC2_EXIT);
			if (pm_config.bat_volt_lp_lmt < BAT_VOLT_LOOP_LMT)
				pdpm->recover = true;
		} else if (thermal_level >= MAX_THERMAL_LEVEL
				|| pdpm->is_temp_out_fc2_range) {
			/* Refresh the waiting contract without renegotiating at
			 * the rate used for active charge-pump regulation.
			 */
			ret = usbpd_pm_request_idle(pdpm);
			effective_fcc_val = usbpd_get_effective_fcc_val(pdpm);
			pr_debug_ratelimited("FC2 thermal hold: level=%d temp_block=%d FCC=%d mA voter=%s pps_rc=%d\n",
				thermal_level, pdpm->is_temp_out_fc2_range,
				effective_fcc_val, get_effective_client(pdpm->fcc_votable), ret);
			if (ret == -EBUSY)
				return PM_IDLE_WAIT_MS;

			/* Thermal policy owns the hold; poll less often. */
			return PM_THERMAL_WAIT_MS;
		} else {
			pr_info("batt_volt-%d is ok, start flash charging\n",
					pdpm->cp.vbat_volt);
			usbpd_pm_move_state(pdpm, PD_PM_STATE_FC2_ENTRY);
		}
		break;

	case PD_PM_STATE_FC2_ENTRY:
		if (pm_config.fc2_disable_sw && !pdpm->sw.charge_limited) {
			if (usbpd_pm_limit_sw(pdpm, true)) {
				usbpd_pm_move_state(pdpm, PD_PM_STATE_FC2_EXIT);
				break;
			}
			usbpd_pm_update_sw_status(pdpm);
		}
		pdpm->pps_busy = 0;
		pdpm->tune_retries = 0;
		pdpm->settle_samples = 0;
		pdpm->request_current = pdpm->apdo_max_curr;
		usbpd_pm_move_state(pdpm, PD_PM_STATE_FC2_ENTRY_1);
		break;

	case PD_PM_STATE_FC2_ENTRY_1:
		target_mv = pdpm->cp.vbat_volt * 2 + BUS_VOLT_INIT_UP;
		if (!usbpd_pm_request_fc2(pdpm, target_mv))
			usbpd_pm_move_state(pdpm, PD_PM_STATE_FC2_ENTRY_2);
		break;

	case PD_PM_STATE_FC2_ENTRY_2:
		target_mv = pdpm->cp.vbat_volt * 2 + BUS_VOLT_INIT_UP;
		/* Compare the sample with the last accepted, not the next, RDO.
		 * IBUS is pump current, not total cable current.
		 */
		pr_info("FC2 settle: step=%u req=%d vbus=%d delta=%d target=%d vbat=%d ibat=%d\n",
			pdpm->tune_retries, pdpm->request_voltage,
			pdpm->cp.vbus_volt, pdpm->request_voltage - pdpm->cp.vbus_volt,
			target_mv, pdpm->cp.vbat_volt, pdpm->cp.ibat_curr);
		if (pd_get_batt_current_thermal_level(pdpm, &thermal_level))
			goto pump_failed;
		if (thermal_level >= MAX_THERMAL_LEVEL ||
		    pd_disable_cp_by_jeita_status(pdpm)) {
			pdpm->recover = true;
			usbpd_pm_move_state(pdpm, PD_PM_STATE_FC2_EXIT);
			break;
		}
		if (pdpm->cp.vbus_volt >= target_mv - FC2_VBUS_LOW_MV &&
		    pdpm->cp.vbus_volt <= target_mv + FC2_VBUS_HIGH_MV) {
			usbpd_pm_move_state(pdpm, PD_PM_STATE_FC2_ENTRY_3);
			break;
		}
		if (pdpm->tune_retries >= FC2_TUNE_RETRIES) {
			/* Allow two more ADC samples, never extra voltage steps. */
			if (pdpm->cp.vbus_volt < target_mv &&
			    pdpm->settle_samples < FC2_SETTLE_SAMPLES) {
				pdpm->settle_samples++;
				break;
			}
			pr_warn("FC2: VBUS did not settle: actual=%d target=%d\n",
				pdpm->cp.vbus_volt, target_mv);
			usbpd_pm_move_state(pdpm, PD_PM_STATE_FC2_EXIT);
			break;
		}
		if (!usbpd_pm_request_fc2(pdpm, pdpm->request_voltage +
				(pdpm->cp.vbus_volt < target_mv ? STEP_MV : -STEP_MV)))
			pdpm->tune_retries++;
		break;

	case PD_PM_STATE_FC2_ENTRY_3:
		/* Recheck after the settling interval, before enabling either pump. */
		target_mv = pdpm->cp.vbat_volt * 2 + BUS_VOLT_INIT_UP;
		if (pdpm->cp.vbus_volt < target_mv - FC2_VBUS_LOW_MV ||
		    pdpm->cp.vbus_volt > target_mv + FC2_VBUS_HIGH_MV ||
		    pd_get_batt_current_thermal_level(pdpm, &thermal_level))
			goto pump_failed;
		if (thermal_level >= MAX_THERMAL_LEVEL ||
		    pd_disable_cp_by_jeita_status(pdpm)) {
			pdpm->recover = true;
			usbpd_pm_move_state(pdpm, PD_PM_STATE_FC2_EXIT);
			break;
		}
		if (pm_config.cp_sec_enable && !pdpm->cp_sec.charge_enabled) {
			if (usbpd_pm_enable_cp_sec(pdpm, true))
				goto pump_failed;
			msleep(30);
			if (usbpd_pm_check_cp_sec_enabled(pdpm) ||
			    !pdpm->cp_sec.charge_enabled)
				goto pump_failed;
		}
		if (!pdpm->cp.charge_enabled) {
			if (usbpd_pm_enable_cp(pdpm, true))
				goto pump_failed;
			msleep(30);
			if (usbpd_pm_check_cp_enabled(pdpm) ||
			    !pdpm->cp.charge_enabled)
				goto pump_failed;
		}
		if (pm_config.fc2_disable_sw && pdpm->sw.charge_enabled) {
			if (usbpd_pm_enable_sw(pdpm, false))
				goto pump_failed;
			usbpd_pm_update_sw_status(pdpm);
		}
		usbpd_pm_move_state(pdpm, PD_PM_STATE_FC2_TUNE);
		ibus_lmt_change_timer = 0;
		fc2_taper_timer = 0;
		break;

pump_failed:
		pr_warn("FC2: pump entry failed, falling back to switching charger\n");
		usbpd_pm_move_state(pdpm, PD_PM_STATE_FC2_EXIT);
		break;

	case PD_PM_STATE_FC2_TUNE:
		usbpd_update_pps_status(pdpm);

		ret = usbpd_pm_fc2_charge_algo(pdpm, &target_mv);
		if (ret == PM_ALGO_RET_THERM_FAULT) {
			pr_info("Move to stop charging:%d\n", ret);
			pdpm->stop_sw = true;
			usbpd_pm_move_state(pdpm, PD_PM_STATE_FC2_EXIT);
			break;
		} else if (ret == PM_ALGO_RET_OTHER_FAULT || ret == PM_ALGO_RET_TAPER_DONE) {
			pr_info("Move to switch charging:%d\n", ret);
			usbpd_pm_move_state(pdpm, PD_PM_STATE_FC2_EXIT);
			break;
		} else if (ret == PM_ALGO_RET_CHG_DISABLED) {
			pr_info("Move to switch charging, will try to recover flash charging:%d\n",
					ret);
			pdpm->recover = true;
			usbpd_pm_move_state(pdpm, PD_PM_STATE_FC2_EXIT);
			break;
		} else if (usbpd_pm_request_fc2(pdpm, target_mv)) {
			break;
		}
		/*stop second charge pump if either of ibus is lower than 400ma during CV*/
		if (pm_config.cp_sec_enable && pdpm->cp_sec.charge_enabled
				&& pdpm->cp.vbat_volt > pm_config.bat_volt_lp_lmt - TAPER_WITH_IBUS_HYS
				&& (pdpm->cp.ibus_curr < TAPER_IBUS_THR
					|| pdpm->cp_sec.ibus_curr < TAPER_IBUS_THR)) {
			pr_info("second cp is disabled due to ibus < 450mA\n");
			usbpd_pm_enable_cp_sec(pdpm, false);
			usbpd_pm_check_cp_sec_enabled(pdpm);
		}
		break;

	case PD_PM_STATE_FC2_EXIT:
		/* Do not restore switch current until the pumps are off. */
		if (!pdpm->cp_valid || pdpm->cp.charge_enabled) {
			usbpd_pm_enable_cp(pdpm, false);
			if (usbpd_pm_check_cp_enabled(pdpm))
				pdpm->cp.charge_enabled = true;
		}
		if (pm_config.cp_sec_enable) {
			if (usbpd_pm_check_cp_sec_enabled(pdpm) || pdpm->cp_sec.charge_enabled) {
				usbpd_pm_enable_cp_sec(pdpm, false);
				if (usbpd_pm_check_cp_sec_enabled(pdpm))
					pdpm->cp_sec.charge_enabled = true;
			}
		}
		ret = usbpd_pm_request_idle(pdpm);
		if (ret && ret != -EBUSY)
			pr_warn_ratelimited("FC2 exit: idle request failed: %d\n", ret);

		if (pdpm->cp.charge_enabled ||
		    (pm_config.cp_sec_enable && pdpm->cp_sec.charge_enabled))
			return PM_WORK_RUN_INTERVAL;

		if (pdpm->fcc_votable)
			vote(pdpm->fcc_votable, BQ_TAPER_FCC_VOTER,
					false, 0);

		usbpd_pm_limit_sw(pdpm, false);

		if (!pdpm->stop_sw && (!pdpm->sw.charge_enabled || pdpm->sw.charge_limited)) {
			usbpd_pm_enable_sw(pdpm, true);
		}

		if (pdpm->stop_sw && (pdpm->sw.charge_enabled || pdpm->sw.charge_limited))
			usbpd_pm_enable_sw(pdpm, false);
		usbpd_pm_update_sw_status(pdpm);

		if (pdpm->recover)
			usbpd_pm_move_state(pdpm, PD_PM_STATE_ENTRY);
		else if (ret != -EBUSY)
			return PM_IDLE_WAIT_MS;
		break;
	default:
		usbpd_pm_move_state(pdpm, PD_PM_STATE_ENTRY);
		break;
	}

	return PM_WORK_RUN_INTERVAL;
}

static void usbpd_pm_workfunc(struct work_struct *work)
{
	struct usbpd_pm *pdpm = container_of(work, struct usbpd_pm,
					pm_work.work);
	unsigned int delay_ms;

	usbpd_pm_update_sw_status(pdpm);
	usbpd_pm_update_cp_status(pdpm);
	usbpd_pm_update_cp_sec_status(pdpm);


	pr_debug("pd_bat_volt_lp_lmt=%d, vbatt_now=%d\n",
			pm_config.bat_volt_lp_lmt, pdpm->cp.vbat_volt);

	delay_ms = usbpd_pm_sm(pdpm);
	if (READ_ONCE(pdpm->pd_active))
		schedule_delayed_work(&pdpm->pm_work, msecs_to_jiffies(delay_ms));

}

static void usbpd_pm_disconnect(struct usbpd_pm *pdpm)
{

	cancel_delayed_work_sync(&pdpm->pm_work);

	if (pdpm->fcc_votable)
		vote(pdpm->fcc_votable, BQ_TAPER_FCC_VOTER,
				false, 0);

	if (pdpm->state != PD_PM_STATE_ENTRY) {
		usbpd_pm_enable_cp(pdpm, false);
		if (pm_config.cp_sec_enable)
			usbpd_pm_enable_cp_sec(pdpm, false);
	}
	usbpd_pm_limit_sw(pdpm, false);
	usbpd_pm_enable_sw(pdpm, true);
	pdpm->pps_supported = false;
	pdpm->jeita_triggered = false;
	pdpm->is_temp_out_fc2_range = false;
	pdpm->bq_cool_warm_done = false;
	pdpm->apdo_selected_pdo = 0;
	memset(&pdpm->pdo, 0, sizeof(pdpm->pdo));
	pm_config.bat_curr_lp_lmt = pdpm->bat_curr_max;
	usbpd_pm_move_state(pdpm, PD_PM_STATE_ENTRY);
}

static void usbpd_pd_contact(struct usbpd_pm *pdpm, bool connected)
{
	if (connected) {
		/* A PPS notification can precede publication of the source PDOs.
		 * Leave the next USB notification free to retry in that case.
		 */
		memset(pdpm->pdo, 0, sizeof(pdpm->pdo));
		usbpd_pm_evaluate_src_caps(pdpm);
		if (!pdpm->pps_supported)
			return;
	}

	WRITE_ONCE(pdpm->pd_active, connected);
	pr_info("pd_active = %d\n", connected);
	if (connected)
		schedule_delayed_work(&pdpm->pm_work, 0);
	else
		usbpd_pm_disconnect(pdpm);
}

static void usb_psy_change_work(struct work_struct *work)
{
	struct usbpd_pm *pdpm = container_of(work, struct usbpd_pm,
					usb_psy_change_work);
	union power_supply_propval val;
	int ret;

	ret = power_supply_get_property(pdpm->usb_psy,
					POWER_SUPPLY_PROP_PD_ACTIVE, &val);
	if (ret) {
		pr_err_ratelimited("Failed to get USB PD state: %d\n", ret);
		return;
	}

	/* A detach can change the port role before we see PD go away. */
	if (val.intval != POWER_SUPPLY_PD_PPS_ACTIVE) {
		if (pdpm->pd_active && !val.intval)
			usbpd_pd_contact(pdpm, false);
		return;
	}

	if (pdpm->pd_active)
		return;

	ret = power_supply_get_property(pdpm->usb_psy,
					POWER_SUPPLY_PROP_TYPEC_POWER_ROLE, &val);
	if (ret) {
		pr_err_ratelimited("Failed to read Type-C power role: %d\n", ret);
		return;
	}

	if (val.intval == POWER_SUPPLY_TYPEC_PR_SINK ||
	    val.intval == POWER_SUPPLY_TYPEC_PR_DUAL)
		usbpd_pd_contact(pdpm, true);
}

static int usbpd_psy_notifier_cb(struct notifier_block *nb,
				 unsigned long event, void *data)
{
	struct usbpd_pm *pdpm = container_of(nb, struct usbpd_pm, nb);
	bool had_cp = !!pdpm->cp_psy;

	if (event != PSY_EVENT_PROP_CHANGED)
		return NOTIFY_OK;

	usbpd_check_cp_psy(pdpm);
	usbpd_check_usb_psy(pdpm);

	/* Let the workqueue coalesce USB changes, not an unrelated CP event.
	 * Also rescan if the charge pump appeared after the PPS contract.
	 */
	if (pdpm->cp_psy && pdpm->usb_psy &&
	    (data == pdpm->usb_psy || !had_cp))
		schedule_work(&pdpm->usb_psy_change_work);

	return NOTIFY_OK;
}

static int pd_policy_parse_dt(struct usbpd_pm *pdpm)
{
	struct device_node *node = pdpm->dev->of_node;
	int rc = 0;

	if (!node) {
		pr_err("device tree node missing\n");
		return -EINVAL;
	}

	rc = of_property_read_u32(node,
			"mi,pd-bat-volt-max", &pdpm->bat_volt_max);
	if (rc < 0)
		pr_err("pd-bat-volt-max property missing, use default val\n");
	else
		pm_config.bat_volt_lp_lmt = pdpm->bat_volt_max;
	pr_info("pm_config.bat_volt_lp_lmt:%d\n", pm_config.bat_volt_lp_lmt);

	rc = of_property_read_u32(node,
			"mi,pd-bat-curr-max", &pdpm->bat_curr_max);
	if (rc < 0)
		pr_err("pd-bat-curr-max property missing, use default val\n");
	else
		pm_config.bat_curr_lp_lmt = pdpm->bat_curr_max;
	pr_info("pm_config.bat_curr_lp_lmt:%d\n", pm_config.bat_curr_lp_lmt);

	rc = of_property_read_u32(node,
			"mi,pd-bus-volt-max", &pdpm->bus_volt_max);
	if (rc < 0)
		pr_err("pd-bus-volt-max property missing, use default val\n");
	else
		pm_config.bus_volt_lp_lmt = pdpm->bus_volt_max;
	pr_info("pm_config.bus_volt_lp_lmt:%d\n", pm_config.bus_volt_lp_lmt);

	rc = of_property_read_u32(node,
			"mi,pd-bus-curr-max", &pdpm->bus_curr_max);
	if (rc < 0)
		pr_err("pd-bus-curr-max property missing, use default val\n");
	else
		pm_config.bus_curr_lp_lmt = pdpm->bus_curr_max;
	pr_info("pm_config.bus_curr_lp_lmt:%d\n", pm_config.bus_curr_lp_lmt);

	rc = of_property_read_u32(node,
			"mi,pd-bus-curr-compensate", &pdpm->bus_curr_compensate);
	if (rc < 0)
		pr_err("pd-bus-curr-compensate property missing, use default val\n");
	else
		pm_config.bus_curr_compensate = pdpm->bus_curr_compensate;
	pr_info("pm_config.bus_curr_compensate:%d\n", pm_config.bus_curr_compensate);

	pdpm->cp_sec_enable = of_property_read_bool(node,
				"mi,cp-sec-enable");
	pm_config.cp_sec_enable = pdpm->cp_sec_enable;

	rc = of_property_read_u32(node,
			"mi,pd-ffc-bat-volt-max", &pdpm->ffc_bat_volt_max);
	pr_info("pdpm->ffc_bat_volt_max:%d\n",
				pdpm->ffc_bat_volt_max);

	return rc;
}

static int usbpd_pm_probe(struct platform_device *pdev)
{
	int ret = 0;
	struct device *dev = &pdev->dev;
	struct usbpd_pm *pdpm;

	pr_info("%s enter\n", __func__);

	pdpm = devm_kzalloc(dev, sizeof(*pdpm), GFP_KERNEL);
	if (!pdpm)
		return -ENOMEM;

	pdpm->dev = dev;

	ret = pd_policy_parse_dt(pdpm);
	if (ret < 0) {
		pr_err("Couldn't parse device tree rc=%d\n", ret);
		return ret;
	}

	platform_set_drvdata(pdev, pdpm);

	usbpd_check_cp_psy(pdpm);
	if (pm_config.cp_sec_enable)
		usbpd_check_cp_sec_psy(pdpm);
	usbpd_check_usb_psy(pdpm);

	INIT_WORK(&pdpm->usb_psy_change_work, usb_psy_change_work);
	INIT_DELAYED_WORK(&pdpm->pm_work, usbpd_pm_workfunc);

	pdpm->nb.notifier_call = usbpd_psy_notifier_cb;
	ret = power_supply_reg_notifier(&pdpm->nb);
	if (ret)
		return ret;

	/* The cable may already be connected at late_initcall time. */
	if (pdpm->cp_psy && pdpm->usb_psy)
		schedule_work(&pdpm->usb_psy_change_work);

	return 0;
}

static int usbpd_pm_remove(struct platform_device *pdev)
{
	struct usbpd_pm *pdpm = platform_get_drvdata(pdev);

	power_supply_unreg_notifier(&pdpm->nb);
	cancel_work_sync(&pdpm->usb_psy_change_work);
	if (pdpm->pd_active)
		usbpd_pd_contact(pdpm, false);
	else
		cancel_delayed_work_sync(&pdpm->pm_work);

	return 0;
}

static const struct of_device_id usbpd_pm_of_match[] = {
	{ .compatible = "xiaomi,usbpd-pm", },
	{},
};

static struct platform_driver usbpd_pm_driver = {
	.driver = {
		.name = "usbpd-pm",
		.owner = THIS_MODULE,
		.of_match_table = of_match_ptr(usbpd_pm_of_match),
	},
	.probe = usbpd_pm_probe,
	.remove = usbpd_pm_remove,
};

static int __init usbpd_pm_init(void)
{
	return platform_driver_register(&usbpd_pm_driver);
}

late_initcall(usbpd_pm_init);

static void __exit usbpd_pm_exit(void)
{
	return platform_driver_unregister(&usbpd_pm_driver);
}
module_exit(usbpd_pm_exit);


