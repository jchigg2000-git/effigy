//! cellarbook: fermentation and cellar-operations log for the cellar crew.

mod cli;
mod db;
mod error;
mod import;
mod models;
mod report;
mod rules;

use std::process::ExitCode;

use clap::Parser;

fn main() -> ExitCode {
    env_logger::Builder::from_env(env_logger::Env::default().default_filter_or("info"))
        .format_timestamp(None)
        .init();

    let args = cli::Cli::parse();
    let outcome = db::open(&args.db).and_then(|mut conn| cli::run(args, &mut conn));
    match outcome {
        Ok(code) => ExitCode::from(code),
        Err(e) => {
            log::error!("{e}");
            ExitCode::from(1)
        }
    }
}
