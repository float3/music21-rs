//! Music21TS's half of the report: its tests, how much of it they reach, and
//! how big it is to install.

use std::fs;
use std::path::Path;
use std::process::Output;

use serde::{Deserialize, Serialize};

use super::suites::{last_line, merged};
use super::{Percent, Subject, Suite, SuiteStatus};
use crate::node::{self, LIBRARY};

/// Where the test run leaves its coverage, from the workspace root.
const LCOV: &str = "target/music21ts.lcov";

/// What the tests reach of the library as compiled, the wasm glue left out.
#[derive(Debug, Serialize, Deserialize, Clone, Copy)]
pub(super) struct LibraryCoverage {
    pub lines: Percent,
    pub functions: Percent,
    pub branches: Percent,
}

/// Builds Music21TS and runs its tests.
pub(super) fn library_suite(workspace_root: &Path) -> (Suite, Option<LibraryCoverage>) {
    let (mut suite, coverage) = build_and_test(workspace_root);
    suite.subject = Subject::Typescript;
    (suite, coverage)
}

fn build_and_test(workspace_root: &Path) -> (Suite, Option<LibraryCoverage>) {
    let suite = |status, detail: Option<String>| Suite {
        detail,
        ..Suite::new(
            "Music21TS tests",
            format!("npm --prefix {LIBRARY} test"),
            status,
        )
    };
    let directory = workspace_root.join(LIBRARY);

    // Building needs the library's dependencies and wasm-pack; where either
    // is missing there is nothing to test.
    if !directory.join("node_modules").is_dir() {
        let reason = format!("run `npm --prefix {LIBRARY} ci` first");
        return (suite(SuiteStatus::Skipped, Some(reason)), None);
    }
    if let Err(err) = std::process::Command::new("wasm-pack")
        .arg("--version")
        .output()
    {
        let reason = format!("wasm-pack is not installed ({err})");
        return (suite(SuiteStatus::Skipped, Some(reason)), None);
    }
    let built = node::output("npm", |command| {
        command.args(["run", "build"]).current_dir(&directory);
    });
    match built {
        Err(err) => {
            let reason = format!("npm is not installed ({err})");
            return (suite(SuiteStatus::Skipped, Some(reason)), None);
        }
        Ok(output) if !output.status.success() => {
            let detail = last_line(&merged(&output));
            return (suite(SuiteStatus::Failed, detail), None);
        }
        Ok(_) => {}
    }

    // A coverage file an earlier run left must not be read as this one's.
    let lcov = workspace_root.join(LCOV);
    let _ = fs::remove_file(&lcov);
    let tested = match run_tests(&directory, &lcov) {
        Ok(output) => output,
        Err(err) => {
            let reason = format!("node is not installed ({err})");
            return (suite(SuiteStatus::Skipped, Some(reason)), None);
        }
    };
    let text = String::from_utf8_lossy(&tested.stdout);
    let (passed, failed) = tap_counts(&text);
    let answer = Suite {
        passed,
        failed,
        failures: tap_failures(&text),
        ..suite(SuiteStatus::from_success(tested.status.success()), None)
    };
    let coverage = fs::read_to_string(&lcov)
        .ok()
        .and_then(|text| read_lcov(&text));
    (answer, coverage)
}

/// The library's tests, as TAP on stdout and coverage in `lcov`.
fn run_tests(directory: &Path, lcov: &Path) -> std::io::Result<Output> {
    node::output("node", |command| {
        command
            .args([
                "--test",
                "--experimental-test-coverage",
                "--test-coverage-include=dist/*.js",
                "--test-reporter=tap",
                "--test-reporter-destination=stdout",
                "--test-reporter=lcov",
            ])
            .arg(format!("--test-reporter-destination={}", lcov.display()))
            .arg("test/*.test.ts")
            .current_dir(directory);
    })
}

/// The `# pass 21` and `# fail 0` lines node ends its TAP with.
fn tap_counts(text: &str) -> (usize, usize) {
    let count = |label: &str| {
        text.lines()
            .rev()
            .find_map(|line| line.strip_prefix(label)?.trim().parse().ok())
            .unwrap_or(0)
    };
    (count("# pass "), count("# fail "))
}

/// The names of the top-level tests that failed, `not ok 3 - the name`.
fn tap_failures(text: &str) -> Vec<String> {
    text.lines()
        .filter_map(|line| line.strip_prefix("not ok "))
        .filter_map(|rest| rest.split_once(" - "))
        .map(|(_, name)| name.trim().to_string())
        .collect()
}

/// Sums an lcov file's counts over its files. None where it has no line.
fn read_lcov(text: &str) -> Option<LibraryCoverage> {
    let sum = |key: &str| -> u64 {
        text.lines()
            .filter_map(|line| line.strip_prefix(key)?.trim().parse::<u64>().ok())
            .sum()
    };
    let percent = |covered: u64, count: u64| Percent {
        count,
        covered,
        percent: if count == 0 {
            0.0
        } else {
            100.0 * covered as f64 / count as f64
        },
    };
    let lines = percent(sum("LH:"), sum("LF:"));
    (lines.count > 0).then(|| LibraryCoverage {
        lines,
        functions: percent(sum("FNH:"), sum("FNF:")),
        branches: percent(sum("BRH:"), sum("BRF:")),
    })
}

/// What `npm install music21ts` fetches, where the library has been built.
pub(super) fn package_size(workspace_root: &Path) -> Option<u64> {
    #[derive(Deserialize)]
    struct Packed {
        size: u64,
    }

    let directory = workspace_root.join(LIBRARY);
    if !directory.join("dist").is_dir() {
        return None;
    }
    // `--ignore-scripts`, or packing would build the library again.
    let output = node::output("npm", |command| {
        command
            .args(["pack", "--dry-run", "--json", "--ignore-scripts"])
            .current_dir(&directory);
    })
    .ok()?;
    let packed: Vec<Packed> = serde_json::from_slice(&output.stdout).ok()?;
    packed.first().map(|package| package.size)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn tap_is_counted_and_its_failures_named() {
        let text = "TAP version 13\nok 1 - a chord\nnot ok 2 - a scale\n    not ok 1 - inner\n# tests 2\n# pass 1\n# fail 1\n";
        assert_eq!(tap_counts(text), (1, 1));
        assert_eq!(tap_failures(text), ["a scale"]);
    }

    #[test]
    fn lcov_is_summed_over_its_files() {
        let text = "SF:a.js\nFNF:2\nFNH:1\nLF:10\nLH:9\nend_of_record\nSF:b.js\nBRF:4\nBRH:3\nLF:10\nLH:6\nend_of_record\n";
        let coverage = read_lcov(text).expect("lines were counted");
        assert_eq!((coverage.lines.covered, coverage.lines.count), (15, 20));
        assert!((coverage.lines.percent - 75.0).abs() < 1e-9);
        assert_eq!(
            (coverage.functions.covered, coverage.functions.count),
            (1, 2)
        );
        assert_eq!((coverage.branches.covered, coverage.branches.count), (3, 4));
        assert!(read_lcov("").is_none());
    }
}
