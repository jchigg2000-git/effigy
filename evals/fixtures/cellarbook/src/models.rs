//! Core domain types shared across the cellar tool.

use std::str::FromStr;

use chrono::NaiveDateTime;

use crate::error::CellarError;

/// Timestamp layout for meter exports and operator input.
pub const TS_FMT: &str = "%Y-%m-%dT%H:%M:%S";

/// Varietals handled as whites for fermentation-temperature rules.
/// Anything not listed is treated as a red (skin-contact) ferment.
const WHITE_VARIETALS: [&str; 6] =
    ["chardonnay", "sauvignon blanc", "riesling", "pinot gris", "viognier", "chenin blanc"];

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Stage {
    Primary,
    Malolactic,
    Aging,
    Bottled,
}

impl Stage {
    pub fn as_str(self) -> &'static str {
        match self {
            Stage::Primary => "primary",
            Stage::Malolactic => "malolactic",
            Stage::Aging => "aging",
            Stage::Bottled => "bottled",
        }
    }
}

impl FromStr for Stage {
    type Err = CellarError;

    fn from_str(s: &str) -> Result<Self, Self::Err> {
        match s.trim().to_ascii_lowercase().as_str() {
            "primary" => Ok(Stage::Primary),
            "malolactic" | "mlf" => Ok(Stage::Malolactic),
            "aging" => Ok(Stage::Aging),
            "bottled" => Ok(Stage::Bottled),
            other => Err(CellarError::Invalid(format!("unknown stage '{other}'"))),
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum AdditionKind {
    Yeast,
    Nutrient,
    So2,
}

impl AdditionKind {
    pub fn as_str(self) -> &'static str {
        match self {
            AdditionKind::Yeast => "yeast",
            AdditionKind::Nutrient => "nutrient",
            AdditionKind::So2 => "so2",
        }
    }

    pub fn unit(self) -> &'static str {
        if self == AdditionKind::Yeast { "g/hL" } else { "mg/L" }
    }
}

impl FromStr for AdditionKind {
    type Err = CellarError;

    fn from_str(s: &str) -> Result<Self, Self::Err> {
        match s.trim().to_ascii_lowercase().as_str() {
            "yeast" => Ok(AdditionKind::Yeast),
            "nutrient" => Ok(AdditionKind::Nutrient),
            "so2" => Ok(AdditionKind::So2),
            other => Err(CellarError::Invalid(format!("unknown addition kind '{other}'"))),
        }
    }
}

/// A lot is one vintage/varietal batch of must or wine, held in one vessel.
#[derive(Debug, Clone)]
pub struct Lot {
    pub code: String,
    pub vintage: i32,
    pub varietal: String,
    pub tank_code: Option<String>,
    pub stage: Stage,
    pub volume_l: f64,
}

impl Lot {
    pub fn is_white(&self) -> bool {
        WHITE_VARIETALS.contains(&self.varietal.to_ascii_lowercase().as_str())
    }
}

#[derive(Debug, Clone, PartialEq)]
pub struct Reading {
    pub tank_code: String,
    pub taken_at: NaiveDateTime,
    pub brix: f64,
    pub temp_c: f64,
    pub density: f64,
}

#[derive(Debug, Clone)]
pub struct Addition {
    pub lot_code: String,
    pub kind: AdditionKind,
    pub amount: f64,
    pub added_at: NaiveDateTime,
    pub note: Option<String>,
}
