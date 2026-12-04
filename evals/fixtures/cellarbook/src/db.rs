//! SQLite persistence for cellarbook.

use std::path::Path;

use chrono::NaiveDateTime;
use rusqlite::types::Type;
use rusqlite::{params, Connection, OptionalExtension, Row};

use crate::error::{CellarError, Result};
use crate::models::{Addition, AdditionKind, Lot, Reading, Stage};

const SCHEMA_VERSION: i64 = 1;

const SCHEMA_V1: &str = "
CREATE TABLE tank (
    code        TEXT PRIMARY KEY,
    kind        TEXT NOT NULL CHECK (kind IN ('tank', 'barrel')),
    capacity_l  REAL NOT NULL CHECK (capacity_l > 0)
);
CREATE TABLE lot (
    id          INTEGER PRIMARY KEY,
    code        TEXT NOT NULL UNIQUE,
    vintage     INTEGER NOT NULL CHECK (vintage BETWEEN 1990 AND 2100),
    varietal    TEXT NOT NULL,
    tank_code   TEXT REFERENCES tank(code),
    stage       TEXT NOT NULL DEFAULT 'primary',
    volume_l    REAL NOT NULL CHECK (volume_l > 0)
);
CREATE TABLE reading (
    tank_code   TEXT NOT NULL REFERENCES tank(code),
    taken_at    TEXT NOT NULL,
    brix        REAL NOT NULL,
    temp_c      REAL NOT NULL,
    density     REAL NOT NULL,
    source      TEXT NOT NULL,
    PRIMARY KEY (tank_code, taken_at)
);
CREATE TABLE addition (
    id          INTEGER PRIMARY KEY,
    lot_code    TEXT NOT NULL REFERENCES lot(code),
    kind        TEXT NOT NULL,
    amount      REAL NOT NULL CHECK (amount > 0),
    added_at    TEXT NOT NULL,
    note        TEXT
);
CREATE TABLE racking (
    id          INTEGER PRIMARY KEY,
    lot_code    TEXT NOT NULL REFERENCES lot(code),
    from_tank   TEXT NOT NULL REFERENCES tank(code),
    to_tank     TEXT NOT NULL REFERENCES tank(code),
    volume_l    REAL NOT NULL,
    lees_l      REAL NOT NULL DEFAULT 0,
    racked_at   TEXT NOT NULL
);
";

const LOT_COLUMNS: &str = "code, vintage, varietal, tank_code, stage, volume_l";

/// Open (and if necessary create) the cellar database at `path`.
pub fn open(path: &Path) -> Result<Connection> {
    let conn = Connection::open(path)?;
    conn.pragma_update(None, "foreign_keys", "ON")?;
    migrate(&conn)?;
    Ok(conn)
}

fn migrate(conn: &Connection) -> Result<()> {
    let current: i64 = conn.pragma_query_value(None, "user_version", |r| r.get(0))?;
    if current > SCHEMA_VERSION {
        return Err(CellarError::Invalid(format!(
            "database schema v{current} is newer than this build (v{SCHEMA_VERSION})"
        )));
    }
    if current < 1 {
        log::info!("creating cellar schema v{SCHEMA_VERSION}");
        conn.execute_batch(SCHEMA_V1)?;
        conn.pragma_update(None, "user_version", SCHEMA_VERSION)?;
    }
    Ok(())
}

fn bad_text(idx: usize, msg: String) -> rusqlite::Error {
    rusqlite::Error::FromSqlConversionFailure(idx, Type::Text, msg.into())
}

fn lot_from_row(row: &Row<'_>) -> rusqlite::Result<Lot> {
    let stage: String = row.get(4)?;
    Ok(Lot {
        code: row.get(0)?,
        vintage: row.get(1)?,
        varietal: row.get(2)?,
        tank_code: row.get(3)?,
        stage: stage.parse::<Stage>().map_err(|e| bad_text(4, e.to_string()))?,
        volume_l: row.get(5)?,
    })
}

fn reading_from_row(row: &Row<'_>) -> rusqlite::Result<Reading> {
    Ok(Reading {
        tank_code: row.get(0)?,
        taken_at: row.get(1)?,
        brix: row.get(2)?,
        temp_c: row.get(3)?,
        density: row.get(4)?,
    })
}

pub fn add_tank(conn: &Connection, code: &str, kind: &str, capacity_l: f64) -> Result<()> {
    if code.trim().is_empty() || capacity_l <= 0.0 || !["tank", "barrel"].contains(&kind) {
        return Err(CellarError::Invalid("vessel needs a code, a positive capacity and kind tank or barrel".into()));
    }
    conn.execute(
        "INSERT INTO tank (code, kind, capacity_l) VALUES (?1, ?2, ?3)",
        params![code, kind, capacity_l],
    )?;
    Ok(())
}

pub fn tank_capacity(conn: &Connection, code: &str) -> Result<f64> {
    conn.query_row("SELECT capacity_l FROM tank WHERE code = ?1", [code], |r| r.get(0))
        .optional()?
        .ok_or_else(|| CellarError::UnknownTank(code.to_string()))
}

/// Check that `tank` exists, is empty and can hold `volume_l`.
fn check_fit(conn: &Connection, tank: &str, volume_l: f64) -> Result<()> {
    let capacity = tank_capacity(conn, tank)?;
    if volume_l > capacity {
        return Err(CellarError::Invalid(format!("{volume_l:.0} L will not fit in {tank} ({capacity:.0} L)")));
    }
    match lot_in_tank(conn, tank)? {
        Some(occupant) => Err(CellarError::Invalid(format!("{tank} already holds lot {}", occupant.code))),
        None => Ok(()),
    }
}

/// Place a new lot in an empty vessel big enough to hold it.
pub fn add_lot(conn: &Connection, lot: &Lot, tank: &str) -> Result<()> {
    check_fit(conn, tank, lot.volume_l)?;
    conn.execute(
        "INSERT INTO lot (code, vintage, varietal, tank_code, stage, volume_l)
         VALUES (?1, ?2, ?3, ?4, ?5, ?6)",
        params![lot.code, lot.vintage, lot.varietal, tank, lot.stage.as_str(), lot.volume_l],
    )?;
    Ok(())
}

fn query_lot(conn: &Connection, column: &str, value: &str) -> Result<Option<Lot>> {
    let sql = format!("SELECT {LOT_COLUMNS} FROM lot WHERE {column} = ?1");
    Ok(conn.query_row(&sql, [value], lot_from_row).optional()?)
}

pub fn find_lot(conn: &Connection, code: &str) -> Result<Lot> {
    query_lot(conn, "code", code)?.ok_or_else(|| CellarError::UnknownLot(code.to_string()))
}

pub fn lot_in_tank(conn: &Connection, tank: &str) -> Result<Option<Lot>> {
    query_lot(conn, "tank_code", tank)
}

/// Every lot currently in a vessel and not yet bottled, ordered by tank code.
pub fn active_lots(conn: &Connection) -> Result<Vec<Lot>> {
    let sql = format!(
        "SELECT {LOT_COLUMNS} FROM lot
         WHERE tank_code IS NOT NULL AND stage <> 'bottled' ORDER BY tank_code"
    );
    let mut stmt = conn.prepare(&sql)?;
    let rows = stmt.query_map([], lot_from_row)?;
    Ok(rows.collect::<rusqlite::Result<Vec<_>>>()?)
}

pub fn set_stage(conn: &Connection, lot_code: &str, stage: Stage) -> Result<()> {
    match conn.execute("UPDATE lot SET stage = ?1 WHERE code = ?2", params![stage.as_str(), lot_code])? {
        0 => Err(CellarError::UnknownLot(lot_code.to_string())),
        _ => Ok(()),
    }
}

/// Insert a meter reading. Returns `false` when the tank already has a reading
/// at that exact timestamp, so re-importing an export is harmless.
pub fn insert_reading(conn: &Connection, r: &Reading, source: &str) -> Result<bool> {
    let n = conn.execute(
        "INSERT OR IGNORE INTO reading (tank_code, taken_at, brix, temp_c, density, source)
         VALUES (?1, ?2, ?3, ?4, ?5, ?6)",
        params![r.tank_code, r.taken_at, r.brix, r.temp_c, r.density, source],
    )?;
    Ok(n == 1)
}

/// Readings for one tank at or after `since`, oldest first.
pub fn readings_since(conn: &Connection, tank: &str, since: NaiveDateTime) -> Result<Vec<Reading>> {
    let mut stmt = conn.prepare(
        "SELECT tank_code, taken_at, brix, temp_c, density FROM reading
         WHERE tank_code = ?1 AND taken_at >= ?2 ORDER BY taken_at",
    )?;
    let rows = stmt.query_map(params![tank, since], reading_from_row)?;
    Ok(rows.collect::<rusqlite::Result<Vec<_>>>()?)
}

pub fn insert_addition(conn: &Connection, a: &Addition) -> Result<()> {
    conn.execute(
        "INSERT INTO addition (lot_code, kind, amount, added_at, note)
         VALUES (?1, ?2, ?3, ?4, ?5)",
        params![a.lot_code, a.kind.as_str(), a.amount, a.added_at, a.note],
    )?;
    Ok(())
}

/// Total of one kind of addition ever made to a lot.
pub fn total_added(conn: &Connection, lot_code: &str, kind: AdditionKind) -> Result<f64> {
    Ok(conn.query_row(
        "SELECT COALESCE(SUM(amount), 0) FROM addition WHERE lot_code = ?1 AND kind = ?2",
        params![lot_code, kind.as_str()],
        |r| r.get(0),
    )?)
}

/// Move a lot into another vessel, leaving `lees_l` of gross lees behind. The
/// racking row and the lot update share one transaction.
pub fn rack_lot(
    conn: &mut Connection,
    lot_code: &str,
    to_tank: &str,
    volume_l: f64,
    lees_l: f64,
    at: NaiveDateTime,
) -> Result<()> {
    let lot = find_lot(conn, lot_code)?;
    let from_tank = lot.tank_code.clone().ok_or_else(|| CellarError::Invalid(format!("lot {lot_code} is in no vessel")))?;
    if from_tank == to_tank {
        return Err(CellarError::Invalid("source and destination are the same vessel".into()));
    }
    if volume_l <= 0.0 || lees_l < 0.0 || volume_l + lees_l > lot.volume_l * 1.02 {
        return Err(CellarError::Invalid(format!(
            "cannot rack {volume_l:.0} L plus {lees_l:.0} L lees out of {:.0} L on record",
            lot.volume_l
        )));
    }
    check_fit(conn, to_tank, volume_l)?;

    let tx = conn.transaction()?;
    tx.execute(
        "INSERT INTO racking (lot_code, from_tank, to_tank, volume_l, lees_l, racked_at)
         VALUES (?1, ?2, ?3, ?4, ?5, ?6)",
        params![lot_code, from_tank, to_tank, volume_l, lees_l, at],
    )?;
    tx.execute(
        "UPDATE lot SET tank_code = ?1, volume_l = ?2 WHERE code = ?3",
        params![to_tank, volume_l, lot_code],
    )?;
    tx.commit()?;
    log::info!("racked {lot_code} from {from_tank} to {to_tank}, {lees_l:.0} L lees left behind");
    Ok(())
}
