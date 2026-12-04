//! Fermentation alert rules and cellar-addition limits.
//!
//! Pure functions: callers load the lot and its readings and pass them in.

use std::fmt;

use chrono::{Duration, NaiveDateTime};

use crate::error::{CellarError, Result};
use crate::models::{AdditionKind, Lot, Reading, Stage};

/// Reds: warn above 30 C, critical above 35 C where the yeast start dying off.
pub const RED_TEMP_WARN_C: f64 = 30.0;
pub const RED_TEMP_CRITICAL_C: f64 = 35.0;
/// Whites are fermented cool to hold on to aromatics.
pub const WHITE_TEMP_WARN_C: f64 = 18.0;
pub const WHITE_TEMP_CRITICAL_C: f64 = 22.0;

/// Stuck: above the residual Brix and fallen less than the minimum over the window.
pub const STUCK_MIN_DROP_BRIX: f64 = 0.5;
pub const STUCK_RESIDUAL_BRIX: f64 = 2.0;
pub const STUCK_WINDOW_HOURS: i64 = 24;

/// Primary ferments are measured daily; flag a longer gap.
pub const STALE_READING_HOURS: i64 = 36;

/// House limits for additions.
pub const SO2_MAX_SINGLE_MG_L: f64 = 60.0;
pub const SO2_TOTAL_CEILING_MG_L: f64 = 150.0;
/// Diammonium phosphate is capped at 960 mg/L (8 lb per 1000 gal).
pub const NUTRIENT_MAX_MG_L: f64 = 960.0;
pub const YEAST_MAX_G_HL: f64 = 40.0;
/// Free SO2 above roughly this level inhibits malolactic bacteria.
pub const MLF_SO2_INHIBITION_MG_L: f64 = 10.0;

#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord)]
pub enum Severity {
    Warning,
    Critical,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum AlertKind {
    HotFerment,
    StuckFerment,
    StaleReadings,
}

#[derive(Debug, Clone)]
pub struct Alert {
    pub tank_code: String,
    pub severity: Severity,
    pub kind: AlertKind,
    pub message: String,
}

impl fmt::Display for Alert {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "[{:?}] {} {:?}: {}", self.severity, self.tank_code, self.kind, self.message)
    }
}

fn alert(tank: &str, severity: Severity, kind: AlertKind, message: String) -> Alert {
    Alert { tank_code: tank.to_string(), severity, kind, message }
}

/// Run every rule that applies to a lot in primary fermentation.
/// `readings` are the recent readings for the lot's tank, oldest first.
pub fn evaluate(lot: &Lot, readings: &[Reading], now: NaiveDateTime) -> Vec<Alert> {
    let (Some(tank), Stage::Primary) = (lot.tank_code.as_deref(), lot.stage) else {
        return Vec::new();
    };
    let Some(latest) = readings.last() else {
        let msg = format!("lot {} has no readings in the lookback window", lot.code);
        return vec![alert(tank, Severity::Warning, AlertKind::StaleReadings, msg)];
    };
    let mut alerts: Vec<Alert> = check_temperature(lot, tank, latest).into_iter().collect();
    alerts.extend(check_stuck(tank, readings, latest));
    if now - latest.taken_at > Duration::hours(STALE_READING_HOURS) {
        let msg = format!("last reading was {}", latest.taken_at);
        alerts.push(alert(tank, Severity::Warning, AlertKind::StaleReadings, msg));
    }
    alerts
}

fn check_temperature(lot: &Lot, tank: &str, latest: &Reading) -> Option<Alert> {
    let (warn, critical) = if lot.is_white() {
        (WHITE_TEMP_WARN_C, WHITE_TEMP_CRITICAL_C)
    } else {
        (RED_TEMP_WARN_C, RED_TEMP_CRITICAL_C)
    };
    let severity = match latest.temp_c {
        t if t > critical => Severity::Critical,
        t if t > warn => Severity::Warning,
        _ => return None,
    };
    let msg = format!(
        "{} must at {:.1} C (limit {warn:.0} C); check cooling and cap punch-down schedule",
        lot.varietal, latest.temp_c
    );
    Some(alert(tank, severity, AlertKind::HotFerment, msg))
}

/// Compare the latest reading with the newest one at least a full window older.
fn check_stuck(tank: &str, readings: &[Reading], latest: &Reading) -> Option<Alert> {
    let cutoff = latest.taken_at - Duration::hours(STUCK_WINDOW_HOURS);
    let earlier = readings.iter().rev().find(|r| r.taken_at <= cutoff)?;
    let drop = earlier.brix - latest.brix;
    if latest.brix <= STUCK_RESIDUAL_BRIX || drop >= STUCK_MIN_DROP_BRIX {
        return None;
    }
    let msg = format!(
        "Brix fell {drop:.1} in {}h with {:.1} Brix still in the must; check nutrient and temperature",
        (latest.taken_at - earlier.taken_at).num_hours(),
        latest.brix
    );
    Some(alert(tank, Severity::Critical, AlertKind::StuckFerment, msg))
}

/// Validate a proposed addition. On success returns advisory warnings for the
/// caller to log; breaking a hard limit is an error and nothing is recorded.
/// `so2_already_added` is the lot's running total in mg/L.
pub fn validate_addition(
    kind: AdditionKind,
    amount: f64,
    stage: Stage,
    so2_already_added: f64,
) -> Result<Vec<String>> {
    let limit = match kind {
        AdditionKind::Yeast => YEAST_MAX_G_HL,
        AdditionKind::Nutrient => NUTRIENT_MAX_MG_L,
        AdditionKind::So2 => SO2_MAX_SINGLE_MG_L,
    };
    if !amount.is_finite() || amount <= 0.0 || amount > limit {
        return Err(CellarError::Invalid(format!(
            "{} amount must be above 0 and at most {limit} {}",
            kind.as_str(),
            kind.unit()
        )));
    }
    let mut warnings = Vec::new();
    if kind == AdditionKind::So2 {
        let projected = so2_already_added + amount;
        if projected > SO2_TOTAL_CEILING_MG_L {
            return Err(CellarError::Invalid(format!(
                "total SO2 would reach {projected:.0} mg/L, house ceiling is {SO2_TOTAL_CEILING_MG_L:.0}"
            )));
        }
        if stage == Stage::Malolactic && amount > MLF_SO2_INHIBITION_MG_L {
            warnings.push(format!("SO2 above {MLF_SO2_INHIBITION_MG_L:.0} mg/L during malolactic can stall the bacteria"));
        }
    }
    Ok(warnings)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn ts(s: &str) -> NaiveDateTime {
        s.parse().unwrap()
    }

    fn lot(varietal: &str) -> Lot {
        let code = "24-PRI-01".to_string();
        Lot { code, vintage: 2024, varietal: varietal.into(), tank_code: Some("T05".into()), stage: Stage::Primary, volume_l: 3000.0 }
    }

    fn reading(at: &str, brix: f64, temp_c: f64) -> Reading {
        Reading { tank_code: "T05".into(), taken_at: ts(at), brix, temp_c, density: 1.04 }
    }

    #[test]
    fn same_temperature_is_critical_for_a_white_but_fine_for_a_red() {
        let readings = [reading("2024-10-05T08:00:00", 15.0, 24.0)];
        let now = ts("2024-10-05T09:00:00");
        let white = evaluate(&lot("Chardonnay"), &readings, now);
        assert!(white.iter().any(|a| a.kind == AlertKind::HotFerment && a.severity == Severity::Critical));
        assert!(evaluate(&lot("Syrah"), &readings, now).is_empty());
    }

    #[test]
    fn flat_brix_over_a_day_is_a_stuck_ferment() {
        let readings = [reading("2024-10-04T08:00:00", 9.4, 22.0), reading("2024-10-05T08:30:00", 9.2, 22.0)];
        let alerts = evaluate(&lot("Pinot Noir"), &readings, ts("2024-10-05T09:00:00"));
        assert!(alerts.iter().any(|a| a.kind == AlertKind::StuckFerment));
    }

    #[test]
    fn so2_ceiling_is_enforced_across_additions() {
        assert!(validate_addition(AdditionKind::So2, 40.0, Stage::Aging, 120.0).is_err());
        assert!(validate_addition(AdditionKind::So2, 40.0, Stage::Aging, 60.0).unwrap().is_empty());
    }
}
