//! Draws from Python's own `random`, the generator music21 draws from, for
//! the crate's functions that leave a choice to their caller.
//!
//! `random.randrange(count)` takes from the generator what `random.choice`
//! over `count` things and `random.randint(0, count - 1)` take, so a seeded
//! run here draws what music21's draws.

use pyo3::prelude::*;

/// A chooser over `random.randrange` that keeps the first Python error,
/// since the crate's choosers answer an index and cannot fail.
pub(crate) struct PythonDraws<'py> {
    randrange: Bound<'py, PyAny>,
    failed: Option<PyErr>,
}

impl<'py> PythonDraws<'py> {
    pub(crate) fn new(py: Python<'py>) -> PyResult<Self> {
        Ok(Self {
            randrange: py.import("random")?.getattr("randrange")?,
            failed: None,
        })
    }

    /// An index below `count`. Nothing to choose from draws nothing and
    /// answers nought, for the crate to refuse; after a Python error every
    /// draw answers nought and [`Self::finish`] raises it.
    pub(crate) fn below(&mut self, count: usize) -> usize {
        if count == 0 || self.failed.is_some() {
            return 0;
        }
        match self
            .randrange
            .call1((count,))
            .and_then(|drawn| drawn.extract::<usize>())
        {
            Ok(index) => index,
            Err(error) => {
                self.failed = Some(error);
                0
            }
        }
    }

    /// The first Python error a draw met, if one did.
    pub(crate) fn finish(self) -> PyResult<()> {
        self.failed.map_or(Ok(()), Err)
    }
}
