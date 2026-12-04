//! Importer for the handheld meter's BRIXLINE export files.
//!
//! ```text
//! #BRIXLINE v2
//! #meter BL-0417
//! #exported 2024-10-03T07:41:00
//! R|T07|2024-10-03T06:55:00|22.4|18.6|1.0951
//! #end 1 0A3C
//! ```
//! Records: tank, time, Brix, temperature (C), density. The `#end` trailer holds
//! the record count and a 16-bit byte-sum checksum (hex) over the record lines,
//! so a damaged transfer from the meter's dock is never half loaded.

use std::fs;
use std::path::Path;

use chrono::NaiveDateTime;
use rusqlite::Connection;

use crate::db;
use crate::error::{CellarError, Result};
use crate::models::{Reading, TS_FMT};

const FORMAT_MAGIC: &str = "BRIXLINE";
const FORMAT_VERSION: u32 = 2;

/// Bounds outside which a reading is a meter fault (probe in air, flat cell).
const BRIX_RANGE: (f64, f64) = (-2.0, 40.0);
const TEMP_C_RANGE: (f64, f64) = (-5.0, 45.0);
const DENSITY_RANGE: (f64, f64) = (0.980, 1.200);

#[derive(Debug)]
pub struct MeterFile {
    pub meter_id: String,
    pub readings: Vec<Reading>,
}

#[derive(Debug, Default)]
pub struct ImportSummary {
    pub inserted: usize,
    pub duplicates: usize,
    pub unknown_tank: usize,
}

fn line_err(line: usize, reason: impl Into<String>) -> CellarError {
    CellarError::MeterFile(format!("line {line}: {}", reason.into()))
}

fn checksum_step(sum: u16, record_line: &str) -> u16 {
    record_line.bytes().fold(sum, |acc, b| acc.wrapping_add(u16::from(b)))
}

fn parse_header(line: &str) -> Result<()> {
    let version = line
        .strip_prefix('#')
        .and_then(|l| l.strip_prefix(FORMAT_MAGIC))
        .and_then(|l| l.trim().strip_prefix('v'))
        .and_then(|v| v.parse::<u32>().ok())
        .ok_or_else(|| CellarError::MeterFile(format!("not a {FORMAT_MAGIC} export")))?;
    if version != FORMAT_VERSION {
        return Err(CellarError::MeterFile(format!("unsupported format version v{version}")));
    }
    Ok(())
}

fn parse_number(line_no: usize, name: &str, text: &str, range: (f64, f64)) -> Result<f64> {
    let value: f64 = text.trim().parse().map_err(|_| line_err(line_no, format!("{name} '{text}' is not a number")))?;
    if !value.is_finite() || value < range.0 || value > range.1 {
        return Err(line_err(line_no, format!("{name} {value} outside plausible range")));
    }
    Ok(value)
}

fn parse_record(line_no: usize, line: &str) -> Result<Reading> {
    let f: Vec<&str> = line.split('|').collect();
    if f.len() != 6 || f[0] != "R" || f[1].trim().is_empty() {
        return Err(line_err(line_no, "expected R|tank|time|brix|temp|density"));
    }
    Ok(Reading {
        tank_code: f[1].trim().to_string(),
        taken_at: NaiveDateTime::parse_from_str(f[2], TS_FMT)
            .map_err(|e| line_err(line_no, format!("bad timestamp '{}': {e}", f[2])))?,
        brix: parse_number(line_no, "brix", f[3], BRIX_RANGE)?,
        temp_c: parse_number(line_no, "temperature", f[4], TEMP_C_RANGE)?,
        density: parse_number(line_no, "density", f[5], DENSITY_RANGE)?,
    })
}

/// Parse and verify a complete export. Nothing is returned unless the record
/// count and checksum in the trailer both match.
pub fn parse_meter_file(text: &str) -> Result<MeterFile> {
    let mut lines = text
        .lines()
        .enumerate()
        .map(|(i, l)| (i + 1, l.trim_end()))
        .filter(|(_, l)| !l.is_empty());
    let (_, header) = lines.next().ok_or_else(|| CellarError::MeterFile("file is empty".into()))?;
    parse_header(header)?;

    let (mut meter_id, mut trailer) = (None, None);
    let mut readings = Vec::new();
    let mut sum: u16 = 0;
    for (line_no, line) in lines {
        if trailer.is_some() {
            return Err(line_err(line_no, "data after #end trailer"));
        }
        if let Some(id) = line.strip_prefix("#meter ") {
            meter_id = Some(id.trim().to_string());
        } else if let Some(rest) = line.strip_prefix("#end ") {
            let mut parts = rest.split_whitespace();
            let count = parts.next().and_then(|c| c.parse::<usize>().ok());
            let crc = parts.next().and_then(|c| u16::from_str_radix(c, 16).ok());
            trailer = Some(count.zip(crc).ok_or_else(|| line_err(line_no, "malformed #end trailer"))?);
        } else if !line.starts_with('#') {
            sum = checksum_step(sum, line);
            readings.push(parse_record(line_no, line)?);
        }
    }

    let (count, crc) = trailer
        .ok_or_else(|| CellarError::MeterFile("missing #end trailer (truncated transfer?)".into()))?;
    if count != readings.len() || crc != sum {
        return Err(CellarError::MeterFile(format!(
            "trailer says {count} records / {crc:04X}, file holds {} / {sum:04X}",
            readings.len()
        )));
    }
    let meter_id = meter_id.ok_or_else(|| CellarError::MeterFile("missing #meter line".into()))?;
    Ok(MeterFile { meter_id, readings })
}

/// Load an export file into the database in a single transaction.
pub fn import_file(conn: &mut Connection, path: &Path) -> Result<ImportSummary> {
    let file = parse_meter_file(&fs::read_to_string(path)?)?;
    log::info!("meter {}: {} readings", file.meter_id, file.readings.len());
    let source = format!("meter:{}", file.meter_id);
    let mut summary = ImportSummary::default();
    let tx = conn.transaction()?;
    for reading in &file.readings {
        match db::tank_capacity(&tx, &reading.tank_code) {
            Err(CellarError::UnknownTank(code)) => {
                log::warn!("skipping reading for unknown tank {code}");
                summary.unknown_tank += 1;
            }
            Err(e) => return Err(e),
            Ok(_) if db::insert_reading(&tx, reading, &source)? => summary.inserted += 1,
            Ok(_) => summary.duplicates += 1,
        }
    }
    tx.commit()?;
    Ok(summary)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn export(records: &[&str], trailer_sum: Option<u16>) -> String {
        let sum = records.iter().fold(0u16, |s, r| checksum_step(s, r));
        format!(
            "#BRIXLINE v2\n#meter BL-0417\n#exported 2024-10-03T07:41:00\n{}\n#end {} {:04X}\n",
            records.join("\n"),
            records.len(),
            trailer_sum.unwrap_or(sum)
        )
    }

    #[test]
    fn accepts_a_good_export_and_rejects_a_damaged_one() {
        let record = "R|T07|2024-10-03T06:55:00|22.4|18.6|1.0951";
        let file = parse_meter_file(&export(&[record], None)).unwrap();
        assert_eq!((file.readings.len(), file.readings[0].temp_c), (1, 18.6));
        let damaged = export(&[record], Some(0x1234));
        assert!(matches!(parse_meter_file(&damaged), Err(CellarError::MeterFile(_))));
        assert!(parse_meter_file(&damaged.replace("#end", "#xnd")).is_err());
    }
}
