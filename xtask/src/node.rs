//! Running Node's command-line tools.

use std::io;
use std::process::{Command, Output};

/// Where music21j-rs lives, from the workspace root.
pub const LIBRARY: &str = "typescript";

/// Runs `npm`, `npx` or `node` and answers what it wrote. Windows installs
/// the first two as `.cmd` files, which `Command` does not find under the
/// bare name, so that name is tried first there.
pub fn output(tool: &str, configure: impl Fn(&mut Command)) -> io::Result<Output> {
    let run = |program: &str| {
        let mut command = Command::new(program);
        configure(&mut command);
        command.output()
    };
    if cfg!(windows) {
        match run(&format!("{tool}.cmd")) {
            Err(err) if err.kind() == io::ErrorKind::NotFound => {}
            answer => return answer,
        }
    }
    run(tool)
}
