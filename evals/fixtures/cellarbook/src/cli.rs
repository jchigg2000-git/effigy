//! Command-line interface: argument definitions and command handlers.

use std::path::PathBuf;

use chrono::{Local, NaiveDate, NaiveDateTime};
use clap::{Parser, Subcommand};
use rusqlite::Connection;

use crate::db;
use crate::error::{CellarError, Result};
use crate::import;
use crate::models::{Addition, AdditionKind, Lot, Stage};
use crate::report;
use crate::rules::{self, Severity};

/// Cellar operations log: readings, additions, rackings, alerts.
#[derive(Debug, Parser)]
#[command(name = "cellarbook", version)]
pub struct Cli {
    /// Path to the cellar database file.
    #[arg(long, env = "CELLARBOOK_DB", default_value = "cellarbook.db")]
    pub db: PathBuf,
    #[command(subcommand)]
    pub command: Command,
}

// Times are local, written 2024-10-03T14:30:00 or "2024-10-03 14:30".
#[derive(Debug, Subcommand)]
pub enum Command {
    /// Register a stainless tank or a barrel (capacity in litres).
    AddTank {
        code: String,
        capacity_l: f64,
        #[arg(long, default_value = "tank")]
        kind: String,
    },
    /// Create a lot and place it in an empty vessel.
    AddLot { code: String, vintage: i32, varietal: String, tank: String, volume_l: f64 },
    /// Import a BRIXLINE export from the handheld meter.
    Import { file: PathBuf },
    /// Log a yeast (g/hL), nutrient (mg/L) or SO2 (mg/L) addition.
    LogAddition {
        lot: String,
        kind: String,
        amount: f64,
        #[arg(long)]
        note: Option<String>,
        #[arg(long)]
        at: Option<String>,
    },
    /// Rack a lot into another tank or barrel (litres moved, lees left behind).
    Rack {
        lot: String,
        to: String,
        volume_l: f64,
        #[arg(long, default_value_t = 0.0)]
        lees_l: f64,
        #[arg(long)]
        at: Option<String>,
    },
    /// Move a lot to a new stage, such as malolactic.
    SetStage { lot: String, stage: String },
    /// Print the weekly tank report (week ends today unless given).
    Report { week_ending: Option<NaiveDate> },
    /// List stuck, hot and neglected ferments right now.
    Alerts,
}

/// Parse an operator-supplied time, falling back to the current local time.
fn parse_when(text: Option<&str>) -> Result<NaiveDateTime> {
    let Some(text) = text else {
        return Ok(Local::now().naive_local());
    };
    ["%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M"]
        .iter()
        .find_map(|layout| NaiveDateTime::parse_from_str(text.trim(), layout).ok())
        .ok_or_else(|| CellarError::Invalid(format!("cannot read time '{text}'")))
}

/// Execute one command. Returns the process exit code: 0 on success, 2 when
/// `alerts` finds a critical condition so a cron job can react to it.
pub fn run(cli: Cli, conn: &mut Connection) -> Result<u8> {
    match cli.command {
        Command::AddTank { code, capacity_l, kind } => {
            db::add_tank(conn, &code, &kind, capacity_l)?;
            println!("added {kind} {code} ({capacity_l:.0} L)");
        }
        Command::AddLot { code, vintage, varietal, tank, volume_l } => {
            let varietal = varietal.trim().to_string();
            let lot = Lot { code, vintage, varietal, tank_code: None, stage: Stage::Primary, volume_l };
            db::add_lot(conn, &lot, &tank)?;
            println!("lot {} ({} {}) filled into {tank}", lot.code, lot.vintage, lot.varietal);
        }
        Command::Import { file } => {
            let s = import::import_file(conn, &file)?;
            println!("imported {}, {} duplicate, {} unknown tank", s.inserted, s.duplicates, s.unknown_tank);
        }
        Command::LogAddition { lot, kind, amount, note, at } => {
            let kind = kind.parse::<AdditionKind>()?;
            let stage = db::find_lot(conn, &lot)?.stage;
            let so2_so_far = db::total_added(conn, &lot, AdditionKind::So2)?;
            for w in rules::validate_addition(kind, amount, stage, so2_so_far)? {
                log::warn!("lot {lot}: {w}");
            }
            let added_at = parse_when(at.as_deref())?;
            db::insert_addition(conn, &Addition { lot_code: lot.clone(), kind, amount, added_at, note })?;
            println!("logged {amount} {} of {} on {lot}", kind.unit(), kind.as_str());
        }
        Command::Rack { lot, to, volume_l, lees_l, at } => {
            db::rack_lot(conn, &lot, &to, volume_l, lees_l, parse_when(at.as_deref())?)?;
            println!("racked {lot} into {to}");
        }
        Command::SetStage { lot, stage } => {
            let stage = stage.parse::<Stage>()?;
            db::set_stage(conn, &lot, stage)?;
            println!("{lot} is now {}", stage.as_str());
        }
        Command::Report { week_ending } => {
            let now = Local::now().naive_local();
            print!("{}", report::weekly_report(conn, week_ending.unwrap_or_else(|| now.date()), now)?);
        }
        Command::Alerts => {
            let alerts = report::current_alerts(conn, Local::now().naive_local())?;
            if alerts.is_empty() {
                println!("no alerts");
            }
            alerts.iter().for_each(|a| println!("{a}"));
            if alerts.iter().any(|a| a.severity == Severity::Critical) {
                return Ok(2);
            }
        }
    }
    Ok(0)
}
