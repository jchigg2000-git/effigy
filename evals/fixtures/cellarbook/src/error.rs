//! Error type shared by every cellarbook module.

use std::io;

use thiserror::Error;

#[derive(Debug, Error)]
pub enum CellarError {
    #[error("database error: {0}")]
    Db(#[from] rusqlite::Error),
    #[error("i/o error: {0}")]
    Io(#[from] io::Error),
    #[error("meter file rejected: {0}")]
    MeterFile(String),
    #[error("invalid input: {0}")]
    Invalid(String),
    #[error("no such tank: {0}")]
    UnknownTank(String),
    #[error("no such lot: {0}")]
    UnknownLot(String),
}

pub type Result<T> = std::result::Result<T, CellarError>;
