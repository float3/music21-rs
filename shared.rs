mod module {
    #[cfg(feature = "python")]
    use pyo3::{prelude::*, types::PyModule};
    use std::error::Error;
    #[cfg(feature = "python")]
    use std::ffi::OsStr;
    #[cfg(feature = "python")]
    use std::path::{Path, PathBuf};
    use std::process::Command;
    use std::str::from_utf8;
    #[cfg(feature = "python")]
    use std::sync::LazyLock;
    #[cfg(feature = "python")]
    use std::sync::atomic::AtomicBool;
    #[cfg(feature = "python")]
    use std::sync::atomic::Ordering;

    #[cfg(feature = "python")]
    static PYTHON_EXE: LazyLock<String> = LazyLock::new(|| {
        if let Some(explicit) = std::env::var("PYO3_PYTHON")
            .ok()
            .filter(|explicit| !explicit.trim().is_empty())
        {
            return explicit;
        }

        let version: (u8, u8) = Python::attach(|py| -> PyResult<(u8, u8)> {
            let sys = py.import("sys")?;
            let version_info = sys.getattr("version_info")?;
            let major: u8 = version_info.get_item(0)?.extract()?;
            let minor: u8 = version_info.get_item(1)?.extract()?;
            Ok((major, minor))
        })
        .unwrap();

        if cfg!(windows) {
            "python.exe".to_string()
        } else {
        format!("python{}.{}", version.0, version.1)
        }
    });

    #[cfg(feature = "python")]
    fn python_venv() -> String {
        if cfg!(windows) {
            "./venv/Scripts/python.exe".to_string()
        } else {
            format!("./venv/bin/{}", python_exe_name())
        }
    }

    #[cfg(feature = "python")]
    fn python_exe_name() -> String {
        Path::new(&*PYTHON_EXE)
            .file_name()
            .and_then(OsStr::to_str)
            .map(ToOwned::to_owned)
            .unwrap_or_else(|| PYTHON_EXE.clone())
    }

    #[cfg(feature = "python")]
    fn should_prepare_venv() -> bool {
        std::env::var("MUSIC21_RS_PREPARE_VENV")
            .map(|value| value == "1" || value.eq_ignore_ascii_case("true"))
            .unwrap_or(false)
    }

    #[cfg(feature = "python")]
    fn git_clone() -> Result<(), Box<dyn Error>> {
        if Path::new("./music21").exists() {
            println!("Repository already cloned.");
            return Ok(());
        }
        match run_command(
            &[
                "git",
                "clone",
                "--depth",
                "1",
                "https://github.com/float3/music21.git",
                "./music21",
            ],
            "git clone",
        ) {
            Ok(_) => Ok(()),
            Err(e) => {
                if Path::new("./music21").exists() {
                    Ok(())
                } else {
                    Err(format!("Failed to clone repository: {e}").into())
                }
            }
        }
    }

    #[cfg(feature = "python")]
    fn create_venv() -> Result<(), Box<dyn Error>> {
        use std::path::Path;

        if Path::new(python_venv().as_str()).exists() {
            println!("venv already created.");
            return Ok(());
        }

        match Path::new(&python_venv()).exists() {
            true => Ok(()),
            false => run_command(&[&PYTHON_EXE, "-m", "venv", "venv"], "create venv"),
        }
    }

    #[cfg(feature = "python")]
    fn install_dependencies() -> Result<(), Box<dyn Error>> {
        run_command(
            &[
                python_venv().as_str(),
                "-m",
                "pip",
                "install",
                "-r",
                "./music21/requirements.txt",
            ],
            "pip install",
        )?;
        Ok(())
    }

    #[cfg(feature = "python")]
    fn pip_upgrade() {
        if let Err(e) = run_command(
            &[
                python_venv().as_str(),
                "-m",
                "pip",
                "install",
                "--upgrade",
                "pip",
            ],
            "pip upgrade",
        ) {
            eprintln!("{e}");
        }
    }

    #[cfg(feature = "python")]
    static PREPARED: AtomicBool = AtomicBool::new(false);

    #[cfg(feature = "python")]
    pub fn prepare() -> Result<(), Box<dyn Error>> {
        if PREPARED.load(Ordering::Acquire) {
            return Ok(());
        }
        println!("preparing environment");
        let res = (|| {
            git_clone()?;
            #[cfg(feature = "python")]
            if should_prepare_venv() {
                create_venv()?;
                pip_upgrade();
                install_dependencies()?;
            }
            Ok(())
        })();
        PREPARED.store(true, Ordering::Release);
        res
    }

    pub fn run_command(args: &[&str], description: &str) -> Result<(), Box<dyn Error>> {
        println!("{} running command: {}", description, args.join(" "));
        let mut cmd = Command::new(args[0]);
        cmd.args(&args[1..]);
        let output = cmd
            .output()
            .map_err(|e| format!("Failed to execute {description}: {e}"))?;
        if output.status.success() {
            Ok(())
        } else {
            let stderr = from_utf8(&output.stderr)
                .map_err(|e| format!("{description} failed: stderr not valid UTF-8: {e}"))?;
            Err(format!("{description} failed: {stderr}").into())
        }
    }

    /// Where a virtualenv holding music21's dependencies is looked for, under
    /// the workspace root, first found first.
    #[cfg(feature = "python")]
    pub const DEPENDENCY_VENVS: [&str; 3] = [".m21venv", "venv", ".venv"];

    /// Whether [`add_venv_sites`] also runs the `.pth` files it finds.
    #[cfg(feature = "python")]
    #[derive(Clone, Copy, Debug, PartialEq, Eq)]
    pub enum PthFiles {
        /// `site.addsitedir` as well: `maturin develop` installs the wheel as
        /// a `.pth`, and a caller that wants the installed wheel needs it.
        Read,
        /// Only the directories go on the path.
        Skip,
    }

    /// Puts the site-packages of the dependency virtualenvs made for the
    /// running Python on `sys.path`, and answers how many it used.
    ///
    /// pyo3 embeds the interpreter `PYO3_PYTHON` names but takes its home from
    /// the base prefix, so a virtualenv's `site-packages` is not on the path
    /// even when it is the interpreter asked for. CI installs the dependencies
    /// into the interpreter itself and has none of these directories.
    ///
    /// A virtualenv made for another Python is passed over: its compiled
    /// packages (numpy among them) fail to import in this interpreter, and
    /// music21 then raises `ImportError` deep inside whatever asked for it.
    /// When every one found is of that kind, that is an error saying so.
    #[cfg(feature = "python")]
    pub fn add_venv_sites(py: Python<'_>, root: &Path, pth: PthFiles) -> PyResult<usize> {
        use pyo3::types::PyList;

        // The virtualenvs present, and those of them this interpreter can use.
        let running = running_python(py)?;
        let present: Vec<PathBuf> = DEPENDENCY_VENVS
            .iter()
            .map(|relative| root.join(relative))
            .filter(|venv| venv.is_dir())
            .collect();
        let usable: Vec<&PathBuf> = present
            .iter()
            .filter(|venv| venv_python(venv).is_none_or(|made| made == running))
            .collect();
        if usable.is_empty()
            && let Some(first) = present.first()
        {
            return Err(wrong_python(first, running));
        }

        let path = py.import("sys")?.getattr("path")?.cast_into::<PyList>()?;
        for venv in &usable {
            // Windows keeps `Lib/site-packages`; POSIX keeps
            // `lib/python3.x/site-packages`.
            let mut sites = vec![
                venv.join("Lib/site-packages"),
                venv.join("lib/site-packages"),
            ];
            if let Ok(entries) = std::fs::read_dir(venv.join("lib")) {
                sites.extend(entries.flatten().map(|entry| entry.path().join("site-packages")));
            }
            for site in sites.into_iter().filter(|site| site.is_dir()) {
                let site = site.to_string_lossy().to_string();
                path.insert(0, &site)?;
                if pth == PthFiles::Read {
                    py.import("site")?.call_method1("addsitedir", (site,))?;
                }
            }
        }
        Ok(usable.len())
    }

    /// The running interpreter's major and minor version.
    #[cfg(feature = "python")]
    fn running_python(py: Python<'_>) -> PyResult<(u8, u8)> {
        let version_info = py.import("sys")?.getattr("version_info")?;
        Ok((
            version_info.get_item(0)?.extract()?,
            version_info.get_item(1)?.extract()?,
        ))
    }

    /// The error for a virtualenv made for another Python than the running one.
    #[cfg(feature = "python")]
    fn wrong_python(venv: &Path, running: (u8, u8)) -> PyErr {
        let (major, minor) = running;
        let made = venv_python(venv)
            .map(|(made_major, made_minor)| format!("{made_major}.{made_minor}"))
            .unwrap_or_default();
        pyo3::exceptions::PyRuntimeError::new_err(format!(
            "{venv} was made for Python {made}, but this process embeds Python {major}.{minor}; \
             its compiled packages will not import here. Make a {major}.{minor} one as \
             .m21venv, venv or .venv (`uv venv <name> --python {major}.{minor}`) and \
             install music21's dependencies into it, or set PYO3_PYTHON to a {made} \
             interpreter and rebuild",
            venv = venv.display(),
        ))
    }

    /// The major and minor version a virtualenv's `pyvenv.cfg` records: uv
    /// writes `version_info`, the standard library's `venv` writes `version`.
    #[cfg(feature = "python")]
    fn venv_python(venv: &Path) -> Option<(u8, u8)> {
        let config = std::fs::read_to_string(venv.join("pyvenv.cfg")).ok()?;
        let value = config.lines().find_map(|line| {
            let (key, value) = line.split_once('=')?;
            matches!(key.trim(), "version_info" | "version").then(|| value.trim().to_string())
        })?;
        let mut parts = value.split('.');
        Some((parts.next()?.parse().ok()?, parts.next()?.parse().ok()?))
    }

    #[cfg(feature = "python")]
    pub type Tables<'py> = pyo3::Bound<'py, PyModule>;

    #[cfg(feature = "python")]
    pub fn init_py(py: Python<'_>) -> pyo3::PyResult<()> {
        let sys = py.import("sys")?;
        let sysconfig = py.import("sysconfig")?;
        let system_site_packages: String = sysconfig
            .call_method1("get_path", ("purelib",))?
            .extract()?;
        let path = sys.getattr("path")?;
        let mut to_extend = vec![system_site_packages, "./music21".to_owned()];
        let venv_site = if cfg!(windows) {
            "./venv/Lib/site-packages".to_string()
        } else {
            format!("./venv/lib/{}/site-packages", python_exe_name())
        };
        if Path::new(&venv_site).exists() {
            to_extend.push(venv_site);
        }
        path.call_method1("extend", (to_extend,))?;
        private_temp_under_nextest(py)
    }

    /// Under nextest, test processes run side by side, and each gets an empty
    /// temporary directory of its own for music21's parsed-score pickles, so
    /// no process reads a pickle another wrote with its classes swapped, or
    /// clears a cache another is reading. A directory belongs to one of
    /// nextest's slots, which two running processes never share, and is
    /// emptied when a process takes it. Under `cargo test` the processes run
    /// one after another and share music21's own directory.
    #[cfg(feature = "python")]
    fn private_temp_under_nextest(py: Python<'_>) -> pyo3::PyResult<()> {
        if std::env::var_os("NEXTEST").is_none() {
            return Ok(());
        }
        let slot = std::env::var("NEXTEST_TEST_GLOBAL_SLOT")
            .unwrap_or_else(|_| format!("pid-{}", std::process::id()));
        let directory = std::env::temp_dir()
            .join("music21-rs-parity")
            .join(format!("slot-{slot}"));
        let _ = std::fs::remove_dir_all(&directory);
        std::fs::create_dir_all(&directory)?;
        py.import("tempfile")?
            .setattr("tempdir", directory.to_string_lossy().to_string())?;
        Ok(())
    }

    /// Dummy function for music21.environment.Environment.
    /// This function does nothing and returns None.
    #[cfg(feature = "python")]
    #[pyfunction]
    fn dummy_environment(py: Python<'_>, _name: &str) -> PyResult<Py<PyAny>> {
        use pyo3::types::PyDict;

        let env = PyDict::new(py);
        env.set_item("warnings", 0)?;
        Ok(env.into_any().unbind())
    }

    /// Creates dummy modules for missing music21 dependencies.
    /// This should be called before importing tables.py.
    #[cfg(feature = "python")]
    fn create_dummy_modules(py: Python) -> PyResult<()> {
        use pyo3::types::PyList;
        use pyo3::types::PyMapping;
        use pyo3::types::PyModule;

        let sys = py.import("sys")?;
        let binding = sys.getattr("modules")?;
        let modules: &Bound<'_, PyMapping> = binding.cast()?;

        let music21_mod = PyModule::new(py, "music21")?;
        let path_list = PyList::new(py, ["./music21"])?;
        let path_list = path_list.into_pyobject(py)?;
        music21_mod.setattr("__path__", path_list)?;
        modules.set_item("music21", music21_mod)?;

        if !modules.contains("music21.chord")? {
            let chord_mod = PyModule::new(py, "music21.chord")?;
            let chord_path = PyList::new(py, ["./music21/chord"])?.into_pyobject(py)?;
            chord_mod.setattr("__path__", chord_path)?;
            modules.set_item("music21.chord", chord_mod)?;
        }

        let env_mod = PyModule::new(py, "music21.environment")?;
        let env_func = wrap_pyfunction!(dummy_environment, py)?;
        env_mod.add("Environment", env_func)?;
        modules.set_item("music21.environment", env_mod)?;

        let exc_mod = PyModule::new(py, "music21.exceptions21")?;
        let builtins = py.import("builtins")?;
        let exception_type = builtins.getattr("Exception")?;
        exc_mod.add("Music21Exception", exception_type)?;
        modules.set_item("music21.exceptions21", exc_mod)?;

        Ok(())
    }

    #[cfg(feature = "python")]
    pub fn init_py_with_dummies(py: Python) -> PyResult<()> {
        create_dummy_modules(py)?;
        Ok(())
    }

    #[cfg(feature = "python")]
    pub fn get_tables(py: Python<'_>) -> Result<Bound<'_, PyModule>, PyErr> {
        use pyo3::exceptions::PyIOError;
        use std::ffi::CStr;
        use std::ffi::CString;
        use std::fs;

        let local_path = "./music21/music21/chord/tables.py";
        let code_string = match fs::read_to_string(local_path) {
            Ok(code) => code,
            Err(local_err) => {
                let url = "https://raw.githubusercontent.com/cuthbertLab/music21/refs/heads/master/music21/chord/tables.py";
                let response = reqwest::blocking::get(url).map_err(|http_err| {
                    PyErr::new::<PyIOError, _>(format!(
                        "Failed reading local tables ({local_err}) and HTTP fallback failed ({http_err})"
                    ))
                })?;
                response
                    .text()
                    .map_err(|e| PyErr::new::<PyIOError, _>(format!("HTTP error: {e}")))?
            }
        };

        let code = CString::new(code_string)
            .map_err(|e| PyErr::new::<PyIOError, _>(format!("CString error: {e}")))?;
        let code: &CStr = &code;
        let tables = PyModule::from_code(py, code, c"tables.py", c"music21.chord.tables")?;
        Ok(tables)
    }
}

pub use module::*;
