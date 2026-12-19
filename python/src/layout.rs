//! music21's `layout`: how a score, a page, a system and a staff are laid
//! out on paper.
//!
//! These are measurements and nothing else, which is why the crate keeps
//! them as plain values and this carries them as plain attributes. A
//! length is written back the way music21 writes it -- `120` stays an
//! `int` and `120.5` a `float` (`layout::Tenths`) -- and a measurement
//! nobody gave is `None`, which is what inherits whatever the score says.
//!
//! `LayoutScore`, `Page`, `System` and `Staff` are not here: those are
//! streams music21 builds a *picture* of a score out of, and what they
//! hold is the page rather than the music.

// music21's own names, kept as music21 spells them.
#![allow(non_snake_case)]

use pyo3::prelude::*;
use pyo3::types::PyDict;

use music21::layout::{
    PageLayout as RsPageLayout, ScoreLayout as RsScoreLayout, StaffLayout as RsStaffLayout,
    StaffType, SystemLayout as RsSystemLayout, Tenths,
};

pyo3::create_exception!(music21_rs_facade, LayoutException, crate::Music21Exception);

/// The names this module hands out.
pub const NAMES: &[&str] = &[
    "LayoutBase",
    "ScoreLayout",
    "PageLayout",
    "SystemLayout",
    "StaffLayout",
    "LayoutException",
];

/// A length as music21 writes it: a whole number where it has no fraction.
fn tenths(value: Option<Tenths>, py: Python<'_>) -> Py<PyAny> {
    match value {
        None => py.None(),
        Some(Tenths::Whole(whole)) => whole
            .into_pyobject(py)
            .map(|value| value.into_any().unbind())
            .unwrap_or_else(|_| py.None()),
        Some(Tenths::Fraction(value)) => value
            .into_pyobject(py)
            .map(|value| value.into_any().unbind())
            .unwrap_or_else(|_| py.None()),
    }
}

/// A length read from what a caller wrote: a whole number stays whole, as
/// music21 keeps it.
fn read_tenths(value: Option<&Bound<'_, PyAny>>) -> PyResult<Option<Tenths>> {
    let Some(value) = value.filter(|value| !value.is_none()) else {
        return Ok(None);
    };
    if let Ok(whole) = value.extract::<i64>() {
        return Ok(Some(Tenths::Whole(whole)));
    }
    let number: f64 = value.extract()?;
    Ok(Some(if number.fract() == 0.0 && number.is_finite() {
        Tenths::Whole(number as i64)
    } else {
        Tenths::Fraction(number)
    }))
}

/// music21's `layout.LayoutBase`: what every layout object is, which says
/// nothing of itself.
#[pyclass(
    name = "LayoutBase",
    module = "music21.layout",
    extends = crate::base::Music21Object,
    subclass,
    skip_from_py_object,
    weakref
)]
pub struct LayoutBase;

impl crate::base::Footing for LayoutBase {
    fn under<T: pyo3::PyClass<BaseType = Self>>(value: T) -> PyClassInitializer<T> {
        crate::base::built(Self).add_subclass(value)
    }
}

#[pymethods]
impl LayoutBase {
    /// Refuses a member nothing here defines, as Python refuses it.
    fn __getattr__(slf: &Bound<'_, Self>, name: &str) -> PyResult<Py<PyAny>> {
        crate::stream::no_site(slf.as_any(), name)
    }

    #[new]
    #[pyo3(signature = (**_keywords))]
    fn new(_keywords: Option<&Bound<'_, PyDict>>) -> PyClassInitializer<Self> {
        crate::base::built(Self)
    }

    fn __repr__(&self) -> &'static str {
        "<music21.layout.LayoutBase>"
    }
}

/// music21's `layout.ScoreLayout`: the scaling and the layouts a score
/// starts with, which MusicXML writes in its `<defaults>`.
#[pyclass(
    name = "ScoreLayout",
    module = "music21.layout",
    extends = LayoutBase,
    subclass,
    skip_from_py_object,
    weakref
)]
pub struct ScoreLayout {
    /// The scaling, which is what a score layout says of itself.
    pub(crate) inner: RsScoreLayout,
    /// The page the score starts on, as the object music21 holds: a
    /// caller who takes it and writes into it is writing into the score's,
    /// which is what music21's own layout code does.
    #[pyo3(get, set)]
    pageLayout: Option<Py<PageLayout>>,
    /// The systems it starts with, likewise.
    #[pyo3(get, set)]
    systemLayout: Option<Py<SystemLayout>>,
    /// The staves it starts with, in order: the same list every time, as
    /// music21's is, so appending to what the getter answers appends to
    /// the score's.
    #[pyo3(get, set)]
    staffLayoutList: Py<pyo3::types::PyList>,
}

#[pymethods]
impl ScoreLayout {
    /// Refuses a member nothing here defines, as Python refuses it.
    fn __getattr__(slf: &Bound<'_, Self>, name: &str) -> PyResult<Py<PyAny>> {
        crate::stream::no_site(slf.as_any(), name)
    }

    #[new]
    #[pyo3(signature = (**keywords))]
    fn new(
        py: Python<'_>,
        keywords: Option<&Bound<'_, PyDict>>,
    ) -> PyResult<PyClassInitializer<Self>> {
        let mut made = Self {
            inner: RsScoreLayout::default(),
            pageLayout: None,
            systemLayout: None,
            staffLayoutList: pyo3::types::PyList::empty(py).unbind(),
        };
        if let Some(keywords) = keywords {
            for (key, value) in keywords {
                let name: String = key.extract()?;
                match name.as_str() {
                    "scalingMillimeters" => {
                        made.inner.scaling_millimeters = read_tenths(Some(&value))?;
                    }
                    "scalingTenths" => made.inner.scaling_tenths = read_tenths(Some(&value))?,
                    // The layouts it starts with, as music21's constructor
                    // takes them.
                    "pageLayout" if !value.is_none() => made.pageLayout = Some(value.extract()?),
                    "systemLayout" if !value.is_none() => {
                        made.systemLayout = Some(value.extract()?);
                    }
                    "staffLayoutList" if !value.is_none() => {
                        made.staffLayoutList = pyo3::types::PyList::new(
                            py,
                            value.try_iter()?.collect::<PyResult<Vec<_>>>()?,
                        )?
                        .unbind();
                    }
                    "pageLayout" | "systemLayout" | "staffLayoutList" => {}
                    other => {
                        return Err(LayoutException::new_err(format!(
                            "a score layout here says nothing of {other}"
                        )));
                    }
                }
            }
        }
        Ok(crate::base::built(made))
    }

    /// How many millimetres the tenths below are.
    #[getter]
    fn scalingMillimeters(&self, py: Python<'_>) -> Py<PyAny> {
        tenths(self.inner.scaling_millimeters, py)
    }

    #[setter]
    fn set_scalingMillimeters(&mut self, value: Option<&Bound<'_, PyAny>>) -> PyResult<()> {
        self.inner.scaling_millimeters = read_tenths(value)?;
        Ok(())
    }

    /// How many tenths the millimetres above are.
    #[getter]
    fn scalingTenths(&self, py: Python<'_>) -> Py<PyAny> {
        tenths(self.inner.scaling_tenths, py)
    }

    #[setter]
    fn set_scalingTenths(&mut self, value: Option<&Bound<'_, PyAny>>) -> PyResult<()> {
        self.inner.scaling_tenths = read_tenths(value)?;
        Ok(())
    }

    /// How many millimetres a number of tenths is, rounded to six places,
    /// or nought where the scaling is not known: music21's
    /// `tenthsToMillimeters`.
    fn tenthsToMillimeters(&self, tenths: f64) -> f64 {
        self.inner.tenths_to_millimeters(tenths)
    }

    /// Equal where everything it lays out is.
    fn __eq__(slf: &Bound<'_, Self>, other: &Bound<'_, PyAny>) -> PyResult<bool> {
        crate::base::alike(slf, other, |mine, theirs| mine.inner == theirs.inner)
    }

    /// By identity, as music21 hashes everything that can change.
    fn __hash__(slf: &Bound<'_, Self>) -> isize {
        crate::base::identity(slf.as_any())
    }

    /// music21's `LayoutBase._reprInternal`, which says nothing: a score
    /// layout is `<music21.layout.ScoreLayout>`.
    fn __repr__(&self) -> &'static str {
        "<music21.layout.ScoreLayout>"
    }

    fn __deepcopy__<'py>(
        slf: &Bound<'py, Self>,
        memo: Option<&Bound<'py, PyAny>>,
    ) -> PyResult<Bound<'py, PyAny>> {
        let py = slf.py();
        let copied = slf.get_type().call0()?;
        let copier = py.import("copy")?.getattr("deepcopy")?;
        let deep = |object: &Bound<'py, PyAny>| -> PyResult<Py<PyAny>> {
            match memo {
                Some(memo) => copier.call1((object, memo)).map(Bound::unbind),
                None => copier.call1((object,)).map(Bound::unbind),
            }
        };
        let (inner, page, system, staves) = {
            let me = slf.borrow();
            (
                me.inner.clone(),
                me.pageLayout.as_ref().map(|held| held.clone_ref(py)),
                me.systemLayout.as_ref().map(|held| held.clone_ref(py)),
                me.staffLayoutList.clone_ref(py),
            )
        };
        let page = match page {
            Some(held) => Some(deep(held.bind(py).as_any())?.extract(py)?),
            None => None,
        };
        let system = match system {
            Some(held) => Some(deep(held.bind(py).as_any())?.extract(py)?),
            None => None,
        };
        let staves = deep(staves.bind(py).as_any())?.extract(py)?;
        {
            let mut copy = copied.extract::<PyRefMut<'_, Self>>()?;
            copy.inner = inner;
            copy.pageLayout = page;
            copy.systemLayout = system;
            copy.staffLayoutList = staves;
        }
        crate::base::copied_from(slf.as_any(), &copied)?;
        Ok(copied)
    }

    fn __copy__<'py>(slf: &Bound<'py, Self>) -> PyResult<Bound<'py, PyAny>> {
        Self::__deepcopy__(slf, None).and_then(crate::base::shallow(slf))
    }

    /// music21 freezes a score by pickling it; the layouts this one holds
    /// are Python objects of their own and go with it.
    fn __reduce__(slf: &Bound<'_, Self>) -> PyResult<crate::Pickled> {
        let py = slf.py();
        let extra = PyDict::new(py);
        let me = slf.borrow();
        extra.set_item("pageLayout", me.pageLayout.as_ref())?;
        extra.set_item("systemLayout", me.systemLayout.as_ref())?;
        extra.set_item("staffLayoutList", &me.staffLayoutList)?;
        crate::pickled_extra(slf, &me.inner, Some(&extra))
    }

    fn __setstate__(slf: &Bound<'_, Self>, state: &Bound<'_, PyAny>) -> PyResult<()> {
        let py = slf.py();
        let (inner, extra) = crate::unpickled_extra::<_, RsScoreLayout>(slf, state)?;
        if let Some(inner) = inner {
            slf.borrow_mut().inner = inner;
        }
        let Some(extra) = extra else {
            return Ok(());
        };
        let extra = extra.bind(py);
        if let Ok(page) = extra.get_item("pageLayout") {
            slf.borrow_mut().pageLayout = page.extract().ok();
        }
        if let Ok(system) = extra.get_item("systemLayout") {
            slf.borrow_mut().systemLayout = system.extract().ok();
        }
        if let Ok(staves) = extra.get_item("staffLayoutList")
            && let Ok(staves) = staves.extract()
        {
            slf.borrow_mut().staffLayoutList = staves;
        }
        Ok(())
    }
}

/// A measurement as music21 writes it in a `repr`, `None` where there is
/// none.
fn said(value: Option<Tenths>) -> String {
    value.map_or_else(|| "None".to_string(), |value| value.to_string())
}

/// music21's `layout.PageLayout`: how a page is laid out, and whether one
/// starts here.
#[pyclass(
    name = "PageLayout",
    module = "music21.layout",
    extends = LayoutBase,
    subclass,
    skip_from_py_object,
    weakref
)]
pub struct PageLayout {
    pub(crate) inner: RsPageLayout,
}

#[pymethods]
impl PageLayout {
    /// Refuses a member nothing here defines, as Python refuses it.
    fn __getattr__(slf: &Bound<'_, Self>, name: &str) -> PyResult<Py<PyAny>> {
        crate::stream::no_site(slf.as_any(), name)
    }

    #[new]
    #[pyo3(signature = (**keywords))]
    fn new(keywords: Option<&Bound<'_, PyDict>>) -> PyResult<PyClassInitializer<Self>> {
        let mut made = Self {
            inner: RsPageLayout::default(),
        };
        if let Some(keywords) = keywords {
            for (key, value) in keywords {
                let name: String = key.extract()?;
                match name.as_str() {
                    "pageNumber" => made.inner.page_number = value.extract()?,
                    "leftMargin" => made.inner.left_margin = read_tenths(Some(&value))?,
                    "rightMargin" => made.inner.right_margin = read_tenths(Some(&value))?,
                    "topMargin" => made.inner.top_margin = read_tenths(Some(&value))?,
                    "bottomMargin" => made.inner.bottom_margin = read_tenths(Some(&value))?,
                    "pageHeight" => made.inner.page_height = read_tenths(Some(&value))?,
                    "pageWidth" => made.inner.page_width = read_tenths(Some(&value))?,
                    "isNew" => made.inner.is_new = value.extract()?,
                    other => {
                        return Err(LayoutException::new_err(format!(
                            "a page layout here says nothing of {other}"
                        )));
                    }
                }
            }
        }
        Ok(crate::base::built(made))
    }

    /// `leftMargin`, where the score says.
    #[getter]
    fn leftMargin(&self, py: Python<'_>) -> Py<PyAny> {
        tenths(self.inner.left_margin, py)
    }

    #[setter]
    fn set_leftMargin(&mut self, value: Option<&Bound<'_, PyAny>>) -> PyResult<()> {
        self.inner.left_margin = read_tenths(value)?;
        Ok(())
    }

    /// `rightMargin`, where the score says.
    #[getter]
    fn rightMargin(&self, py: Python<'_>) -> Py<PyAny> {
        tenths(self.inner.right_margin, py)
    }

    #[setter]
    fn set_rightMargin(&mut self, value: Option<&Bound<'_, PyAny>>) -> PyResult<()> {
        self.inner.right_margin = read_tenths(value)?;
        Ok(())
    }

    /// `topMargin`, where the score says.
    #[getter]
    fn topMargin(&self, py: Python<'_>) -> Py<PyAny> {
        tenths(self.inner.top_margin, py)
    }

    #[setter]
    fn set_topMargin(&mut self, value: Option<&Bound<'_, PyAny>>) -> PyResult<()> {
        self.inner.top_margin = read_tenths(value)?;
        Ok(())
    }

    /// `bottomMargin`, where the score says.
    #[getter]
    fn bottomMargin(&self, py: Python<'_>) -> Py<PyAny> {
        tenths(self.inner.bottom_margin, py)
    }

    #[setter]
    fn set_bottomMargin(&mut self, value: Option<&Bound<'_, PyAny>>) -> PyResult<()> {
        self.inner.bottom_margin = read_tenths(value)?;
        Ok(())
    }

    /// `pageHeight`, where the score says.
    #[getter]
    fn pageHeight(&self, py: Python<'_>) -> Py<PyAny> {
        tenths(self.inner.page_height, py)
    }

    #[setter]
    fn set_pageHeight(&mut self, value: Option<&Bound<'_, PyAny>>) -> PyResult<()> {
        self.inner.page_height = read_tenths(value)?;
        Ok(())
    }

    /// `pageWidth`, where the score says.
    #[getter]
    fn pageWidth(&self, py: Python<'_>) -> Py<PyAny> {
        tenths(self.inner.page_width, py)
    }

    #[setter]
    fn set_pageWidth(&mut self, value: Option<&Bound<'_, PyAny>>) -> PyResult<()> {
        self.inner.page_width = read_tenths(value)?;
        Ok(())
    }

    /// The page's number, where it says.
    #[getter]
    fn pageNumber(&self) -> Option<i64> {
        self.inner.page_number
    }

    #[setter]
    fn set_pageNumber(&mut self, value: Option<i64>) {
        self.inner.page_number = value;
    }

    /// Whether a new page starts here.
    #[getter]
    fn isNew(&self) -> Option<bool> {
        self.inner.is_new
    }

    #[setter]
    fn set_isNew(&mut self, #[pyo3(from_py_with = crate::truthy_or_none)] value: Option<bool>) {
        self.inner.is_new = value;
    }

    /// Equal where everything it lays out is.
    fn __eq__(slf: &Bound<'_, Self>, other: &Bound<'_, PyAny>) -> PyResult<bool> {
        crate::base::alike(slf, other, |mine, theirs| mine.inner == theirs.inner)
    }

    /// By identity, as music21 hashes everything that can change.
    fn __hash__(slf: &Bound<'_, Self>) -> isize {
        crate::base::identity(slf.as_any())
    }

    fn __repr__(&self) -> &'static str {
        "<music21.layout.PageLayout>"
    }

    fn __deepcopy__<'py>(
        slf: &Bound<'py, Self>,
        _memo: Option<&Bound<'py, PyAny>>,
    ) -> PyResult<Bound<'py, PyAny>> {
        let copied = slf.get_type().call0()?;
        {
            let me = slf.borrow();
            let mut copy = copied.extract::<PyRefMut<'_, Self>>()?;
            copy.inner = me.inner.clone();
        }
        crate::base::copied_from(slf.as_any(), &copied)?;
        Ok(copied)
    }

    fn __copy__<'py>(slf: &Bound<'py, Self>) -> PyResult<Bound<'py, PyAny>> {
        Self::__deepcopy__(slf, None).and_then(crate::base::shallow(slf))
    }

    fn __reduce__(slf: &Bound<'_, Self>) -> PyResult<crate::Pickled> {
        crate::pickled(slf, &slf.borrow().inner)
    }

    fn __setstate__(slf: &Bound<'_, Self>, state: &Bound<'_, PyAny>) -> PyResult<()> {
        if let Some(inner) = crate::unpickled::<_, RsPageLayout>(slf, state)? {
            slf.borrow_mut().inner = inner;
        }
        Ok(())
    }
}

/// music21's `layout.SystemLayout`: how a system is laid out, and whether
/// one starts here.
#[pyclass(
    name = "SystemLayout",
    module = "music21.layout",
    extends = LayoutBase,
    subclass,
    skip_from_py_object,
    weakref
)]
pub struct SystemLayout {
    pub(crate) inner: RsSystemLayout,
}

#[pymethods]
impl SystemLayout {
    /// Refuses a member nothing here defines, as Python refuses it.
    fn __getattr__(slf: &Bound<'_, Self>, name: &str) -> PyResult<Py<PyAny>> {
        crate::stream::no_site(slf.as_any(), name)
    }

    #[new]
    #[pyo3(signature = (**keywords))]
    fn new(keywords: Option<&Bound<'_, PyDict>>) -> PyResult<PyClassInitializer<Self>> {
        let mut made = Self {
            inner: RsSystemLayout::default(),
        };
        if let Some(keywords) = keywords {
            for (key, value) in keywords {
                let name: String = key.extract()?;
                match name.as_str() {
                    "leftMargin" => made.inner.left_margin = read_tenths(Some(&value))?,
                    "rightMargin" => made.inner.right_margin = read_tenths(Some(&value))?,
                    "topMargin" => made.inner.top_margin = read_tenths(Some(&value))?,
                    "bottomMargin" => made.inner.bottom_margin = read_tenths(Some(&value))?,
                    "distance" => made.inner.distance = read_tenths(Some(&value))?,
                    "topDistance" => made.inner.top_distance = read_tenths(Some(&value))?,
                    "isNew" => made.inner.is_new = value.extract()?,
                    other => {
                        return Err(LayoutException::new_err(format!(
                            "a system layout here says nothing of {other}"
                        )));
                    }
                }
            }
        }
        Ok(crate::base::built(made))
    }

    /// `leftMargin`, where the score says.
    #[getter]
    fn leftMargin(&self, py: Python<'_>) -> Py<PyAny> {
        tenths(self.inner.left_margin, py)
    }

    #[setter]
    fn set_leftMargin(&mut self, value: Option<&Bound<'_, PyAny>>) -> PyResult<()> {
        self.inner.left_margin = read_tenths(value)?;
        Ok(())
    }

    /// `rightMargin`, where the score says.
    #[getter]
    fn rightMargin(&self, py: Python<'_>) -> Py<PyAny> {
        tenths(self.inner.right_margin, py)
    }

    #[setter]
    fn set_rightMargin(&mut self, value: Option<&Bound<'_, PyAny>>) -> PyResult<()> {
        self.inner.right_margin = read_tenths(value)?;
        Ok(())
    }

    /// `topMargin`, where the score says.
    #[getter]
    fn topMargin(&self, py: Python<'_>) -> Py<PyAny> {
        tenths(self.inner.top_margin, py)
    }

    #[setter]
    fn set_topMargin(&mut self, value: Option<&Bound<'_, PyAny>>) -> PyResult<()> {
        self.inner.top_margin = read_tenths(value)?;
        Ok(())
    }

    /// `bottomMargin`, where the score says.
    #[getter]
    fn bottomMargin(&self, py: Python<'_>) -> Py<PyAny> {
        tenths(self.inner.bottom_margin, py)
    }

    #[setter]
    fn set_bottomMargin(&mut self, value: Option<&Bound<'_, PyAny>>) -> PyResult<()> {
        self.inner.bottom_margin = read_tenths(value)?;
        Ok(())
    }

    /// How far the system stands from the one before.
    #[getter]
    fn distance(&self, py: Python<'_>) -> Py<PyAny> {
        tenths(self.inner.distance, py)
    }

    #[setter]
    fn set_distance(&mut self, value: Option<&Bound<'_, PyAny>>) -> PyResult<()> {
        self.inner.distance = read_tenths(value)?;
        Ok(())
    }

    /// How far the first system of a page stands from its top.
    #[getter]
    fn topDistance(&self, py: Python<'_>) -> Py<PyAny> {
        tenths(self.inner.top_distance, py)
    }

    #[setter]
    fn set_topDistance(&mut self, value: Option<&Bound<'_, PyAny>>) -> PyResult<()> {
        self.inner.top_distance = read_tenths(value)?;
        Ok(())
    }

    /// Whether a new system starts here.
    #[getter]
    fn isNew(&self) -> Option<bool> {
        self.inner.is_new
    }

    #[setter]
    fn set_isNew(&mut self, #[pyo3(from_py_with = crate::truthy_or_none)] value: Option<bool>) {
        self.inner.is_new = value;
    }

    /// Equal where everything it lays out is.
    fn __eq__(slf: &Bound<'_, Self>, other: &Bound<'_, PyAny>) -> PyResult<bool> {
        crate::base::alike(slf, other, |mine, theirs| mine.inner == theirs.inner)
    }

    /// By identity, as music21 hashes everything that can change.
    fn __hash__(slf: &Bound<'_, Self>) -> isize {
        crate::base::identity(slf.as_any())
    }

    fn __repr__(&self) -> &'static str {
        "<music21.layout.SystemLayout>"
    }

    fn __deepcopy__<'py>(
        slf: &Bound<'py, Self>,
        _memo: Option<&Bound<'py, PyAny>>,
    ) -> PyResult<Bound<'py, PyAny>> {
        let copied = slf.get_type().call0()?;
        {
            let me = slf.borrow();
            let mut copy = copied.extract::<PyRefMut<'_, Self>>()?;
            copy.inner = me.inner.clone();
        }
        crate::base::copied_from(slf.as_any(), &copied)?;
        Ok(copied)
    }

    fn __copy__<'py>(slf: &Bound<'py, Self>) -> PyResult<Bound<'py, PyAny>> {
        Self::__deepcopy__(slf, None).and_then(crate::base::shallow(slf))
    }

    fn __reduce__(slf: &Bound<'_, Self>) -> PyResult<crate::Pickled> {
        crate::pickled(slf, &slf.borrow().inner)
    }

    fn __setstate__(slf: &Bound<'_, Self>, state: &Bound<'_, PyAny>) -> PyResult<()> {
        if let Some(inner) = crate::unpickled::<_, RsSystemLayout>(slf, state)? {
            slf.borrow_mut().inner = inner;
        }
        Ok(())
    }
}

/// music21's `layout.StaffLayout`: how a staff is laid out, how big it is
/// and what it is for.
#[pyclass(
    name = "StaffLayout",
    module = "music21.layout",
    extends = LayoutBase,
    subclass,
    skip_from_py_object,
    weakref
)]
pub struct StaffLayout {
    pub(crate) inner: RsStaffLayout,
    /// The size as the number it was given, which music21 keeps.
    ///
    /// **music21's `staffSize` is a plain attribute, and only its
    /// constructor floats what it is handed**: `StaffLayout(staffSize=113)`
    /// reads back `113.0`, and `sl.staffSize = 80` reads back `80` -- which
    /// is what its own `divideByPages` example prints, the hidden staff's
    /// size having been *assigned* rather than given. The crate keeps the
    /// size as a float, so the facade keeps the object beside it.
    given_size: Option<Py<PyAny>>,
}

#[pymethods]
impl StaffLayout {
    /// Refuses a member nothing here defines, as Python refuses it.
    fn __getattr__(slf: &Bound<'_, Self>, name: &str) -> PyResult<Py<PyAny>> {
        crate::stream::no_site(slf.as_any(), name)
    }

    #[new]
    #[pyo3(signature = (**keywords))]
    fn new(keywords: Option<&Bound<'_, PyDict>>) -> PyResult<PyClassInitializer<Self>> {
        let mut made = Self {
            inner: RsStaffLayout::default(),
            given_size: None,
        };
        if let Some(keywords) = keywords {
            for (key, value) in keywords {
                let name: String = key.extract()?;
                match name.as_str() {
                    "distance" => made.inner.distance = read_tenths(Some(&value))?,
                    "staffNumber" => made.inner.staff_number = value.extract()?,
                    "staffSize" => {
                        // music21's own constructor floats it.
                        made.inner.staff_size = value.extract()?;
                        made.given_size = made
                            .inner
                            .staff_size
                            .map(|size| -> PyResult<Py<PyAny>> {
                                Ok(size.into_pyobject(value.py())?.into_any().unbind())
                            })
                            .transpose()?;
                    }
                    "staffLines" => made.inner.staff_lines = value.extract()?,
                    "hidden" => made.inner.hidden = value.extract()?,
                    "staffType" => {
                        made.inner.staff_type = read_staff_type(&value)?;
                    }
                    other => {
                        return Err(LayoutException::new_err(format!(
                            "a staff layout here says nothing of {other}"
                        )));
                    }
                }
            }
        }
        Ok(crate::base::built(made))
    }

    /// How far the staff stands from the one above.
    #[getter]
    fn distance(&self, py: Python<'_>) -> Py<PyAny> {
        tenths(self.inner.distance, py)
    }

    #[setter]
    fn set_distance(&mut self, value: Option<&Bound<'_, PyAny>>) -> PyResult<()> {
        self.inner.distance = read_tenths(value)?;
        Ok(())
    }

    /// Which staff of its part it is, where it says.
    #[getter]
    fn staffNumber(&self) -> Option<i64> {
        self.inner.staff_number
    }

    #[setter]
    fn set_staffNumber(&mut self, value: Option<i64>) {
        self.inner.staff_number = value;
    }

    /// Its size, as a percentage of the ordinary staff's: the number it
    /// was given, since music21 keeps a plain attribute here and only its
    /// constructor floats what it is handed.
    #[getter]
    fn staffSize(&self, py: Python<'_>) -> Option<Py<PyAny>> {
        match &self.given_size {
            Some(given) => Some(given.clone_ref(py)),
            None => self.inner.staff_size.and_then(|size| {
                size.into_pyobject(py)
                    .ok()
                    .map(|held| held.into_any().unbind())
            }),
        }
    }

    #[setter]
    fn set_staffSize(&mut self, value: Option<&Bound<'_, PyAny>>) -> PyResult<()> {
        match value.filter(|given| !given.is_none()) {
            None => {
                self.inner.staff_size = None;
                self.given_size = None;
            }
            Some(given) => {
                self.inner.staff_size = Some(given.extract()?);
                self.given_size = Some(given.clone().unbind());
            }
        }
        Ok(())
    }

    /// How many lines it has, where not five.
    #[getter]
    fn staffLines(&self) -> Option<i64> {
        self.inner.staff_lines
    }

    #[setter]
    fn set_staffLines(&mut self, value: Option<i64>) {
        self.inner.staff_lines = value;
    }

    /// What the staff is for: music21's `staffType`, a member of
    /// `stream.enums.StaffType`.
    #[getter]
    fn staffType<'py>(&self, py: Python<'py>) -> PyResult<Bound<'py, PyAny>> {
        crate::streamenums::staff_type(py, self.inner.staff_type.as_str())
    }

    #[setter]
    fn set_staffType(&mut self, value: &Bound<'_, PyAny>) -> PyResult<()> {
        self.inner.staff_type = read_staff_type(value)?;
        Ok(())
    }

    /// Whether it is hidden, or nothing to inherit whatever the part says.
    #[getter]
    fn hidden(&self) -> Option<bool> {
        self.inner.hidden
    }

    #[setter]
    fn set_hidden(&mut self, #[pyo3(from_py_with = crate::truthy_or_none)] value: Option<bool>) {
        self.inner.hidden = value;
    }

    /// Equal where everything it lays out is.
    fn __eq__(slf: &Bound<'_, Self>, other: &Bound<'_, PyAny>) -> PyResult<bool> {
        crate::base::alike(slf, other, |mine, theirs| mine.inner == theirs.inner)
    }

    /// By identity, as music21 hashes everything that can change.
    fn __hash__(slf: &Bound<'_, Self>) -> isize {
        crate::base::identity(slf.as_any())
    }

    /// music21's `_reprInternal`, which writes each measurement as Python
    /// writes the number it holds -- so a size its constructor floated is
    /// `113.0` and one a caller assigned is `80`.
    fn __repr__(slf: &Bound<'_, Self>) -> String {
        let py = slf.py();
        let me = slf.borrow();
        let size = me.staffSize(py).map_or_else(
            || "None".to_string(),
            |size| {
                size.bind(py)
                    .repr()
                    .map_or_else(|_| "None".to_string(), |said| said.to_string())
            },
        );
        format!(
            "<music21.layout.StaffLayout distance {}, staffNumber {}, staffSize {size}, staffLines {}>",
            said(me.inner.distance),
            me.inner
                .staff_number
                .map_or_else(|| "None".to_string(), |number| number.to_string()),
            me.inner
                .staff_lines
                .map_or_else(|| "None".to_string(), |lines| lines.to_string())
        )
    }

    fn __deepcopy__<'py>(
        slf: &Bound<'py, Self>,
        _memo: Option<&Bound<'py, PyAny>>,
    ) -> PyResult<Bound<'py, PyAny>> {
        let py = slf.py();
        let copied = slf.get_type().call0()?;
        {
            let me = slf.borrow();
            let mut copy = copied.extract::<PyRefMut<'_, Self>>()?;
            copy.inner = me.inner.clone();
            // The number the size was given as goes across: music21's own
            // `divideByPages` deep-copies the layouts it lays out, and the
            // hidden staff's `staffSize 80` its example prints is read off
            // one of those copies.
            copy.given_size = me.given_size.as_ref().map(|given| given.clone_ref(py));
        }
        crate::base::copied_from(slf.as_any(), &copied)?;
        Ok(copied)
    }

    fn __copy__<'py>(slf: &Bound<'py, Self>) -> PyResult<Bound<'py, PyAny>> {
        Self::__deepcopy__(slf, None).and_then(crate::base::shallow(slf))
    }

    fn __reduce__(slf: &Bound<'_, Self>) -> PyResult<crate::Pickled> {
        let py = slf.py();
        let extra = PyDict::new(py);
        if let Some(given) = &slf.borrow().given_size {
            extra.set_item("staffSize", given.bind(py))?;
        }
        crate::pickled_extra(slf, &slf.borrow().inner, Some(&extra))
    }

    fn __setstate__(slf: &Bound<'_, Self>, state: &Bound<'_, PyAny>) -> PyResult<()> {
        let py = slf.py();
        let (inner, extra) = crate::unpickled_extra::<_, RsStaffLayout>(slf, state)?;
        if let Some(inner) = inner {
            slf.borrow_mut().inner = inner;
        }
        if let Some(extra) = extra
            && let Ok(given) = extra.bind(py).get_item("staffSize")
        {
            slf.borrow_mut().given_size = Some(given.unbind());
        }
        Ok(())
    }
}

/// What a staff is for, by music21's name for it.
fn read_staff_type(value: &Bound<'_, PyAny>) -> PyResult<StaffType> {
    if value.is_none() {
        return Ok(StaffType::default());
    }
    let said = value
        .getattr("value")
        .and_then(|value| value.extract::<String>())
        .or_else(|_| value.extract::<String>())?;
    StaffType::from_name(&said)
        .ok_or_else(|| LayoutException::new_err(format!("no staff is of the type {said}")))
}

/// Where the layout classes are found: music21's own `layout` for a score
/// built into music21's streams, which its reader makes and nothing
/// installed stands in for, and this package for its own.
pub(crate) fn classes_from(py: Python<'_>, music21: bool) -> PyResult<Bound<'_, PyModule>> {
    match music21 {
        true => py.import("music21.layout"),
        false => py.import("music21_rs"),
    }
}

/// A crate layout as an object of the classes `module` holds. A
/// measurement nobody gave stays `None`.
pub(crate) fn layout_object<'py>(
    module: &Bound<'py, PyModule>,
    layout: &music21::layout::Layout,
) -> PyResult<Bound<'py, PyAny>> {
    use music21::layout::Layout;

    let py = module.py();
    let module = module.clone();
    let keywords = PyDict::new(py);
    let made = match layout {
        Layout::Score(score) => {
            keywords.set_item("scalingMillimeters", tenths(score.scaling_millimeters, py))?;
            keywords.set_item("scalingTenths", tenths(score.scaling_tenths, py))?;
            if let Some(page) = &score.page_layout {
                keywords.set_item("pageLayout", page_object(py, &module, page)?)?;
            }
            if let Some(system) = &score.system_layout {
                keywords.set_item("systemLayout", system_object(py, &module, system)?)?;
            }
            let staves = score
                .staff_layouts
                .iter()
                .map(|staff| staff_object(py, &module, staff))
                .collect::<PyResult<Vec<_>>>()?;
            keywords.set_item("staffLayoutList", staves)?;
            module.getattr("ScoreLayout")?.call((), Some(&keywords))?
        }
        Layout::Page(page) => page_object(py, &module, page)?,
        Layout::System(system) => system_object(py, &module, system)?,
        Layout::Staff(staff) => staff_object(py, &module, staff)?,
    };
    Ok(made)
}

fn page_object<'py>(
    py: Python<'py>,
    module: &Bound<'py, PyModule>,
    page: &RsPageLayout,
) -> PyResult<Bound<'py, PyAny>> {
    let keywords = PyDict::new(py);
    keywords.set_item("pageNumber", page.page_number)?;
    keywords.set_item("leftMargin", tenths(page.left_margin, py))?;
    keywords.set_item("rightMargin", tenths(page.right_margin, py))?;
    keywords.set_item("topMargin", tenths(page.top_margin, py))?;
    keywords.set_item("bottomMargin", tenths(page.bottom_margin, py))?;
    keywords.set_item("pageHeight", tenths(page.page_height, py))?;
    keywords.set_item("pageWidth", tenths(page.page_width, py))?;
    keywords.set_item("isNew", page.is_new)?;
    module.getattr("PageLayout")?.call((), Some(&keywords))
}

fn system_object<'py>(
    py: Python<'py>,
    module: &Bound<'py, PyModule>,
    system: &RsSystemLayout,
) -> PyResult<Bound<'py, PyAny>> {
    let keywords = PyDict::new(py);
    keywords.set_item("leftMargin", tenths(system.left_margin, py))?;
    keywords.set_item("rightMargin", tenths(system.right_margin, py))?;
    keywords.set_item("distance", tenths(system.distance, py))?;
    keywords.set_item("topDistance", tenths(system.top_distance, py))?;
    keywords.set_item("isNew", system.is_new)?;
    let made = module.getattr("SystemLayout")?.call((), Some(&keywords))?;
    // music21's constructor takes neither margin; its reader sets them.
    if system.top_margin.is_some() {
        made.setattr("topMargin", tenths(system.top_margin, py))?;
    }
    if system.bottom_margin.is_some() {
        made.setattr("bottomMargin", tenths(system.bottom_margin, py))?;
    }
    Ok(made)
}

fn staff_object<'py>(
    py: Python<'py>,
    module: &Bound<'py, PyModule>,
    staff: &RsStaffLayout,
) -> PyResult<Bound<'py, PyAny>> {
    let keywords = PyDict::new(py);
    keywords.set_item("distance", tenths(staff.distance, py))?;
    keywords.set_item("staffNumber", staff.staff_number)?;
    keywords.set_item("staffLines", staff.staff_lines)?;
    keywords.set_item("hidden", staff.hidden)?;
    // music21's `layout` carries its `StaffType`; this package's is the
    // one `stream.enums` holds.
    let kind = match module.getattr("StaffType") {
        Ok(class) => class.call1((staff.staff_type.as_str(),))?,
        Err(_) => crate::streamenums::staff_type(py, staff.staff_type.as_str())?,
    };
    keywords.set_item("staffType", kind)?;
    let made = module.getattr("StaffLayout")?.call((), Some(&keywords))?;
    // As music21's reader sets it, past the constructor's `float`: a
    // whole size stays an `int`.
    if let Some(size) = staff.staff_size {
        let size = match size.fract() == 0.0 && size.is_finite() {
            true => Tenths::Whole(size as i64),
            false => Tenths::Fraction(size),
        };
        made.setattr("staffSize", tenths(Some(size), py))?;
    }
    Ok(made)
}

/// A crate staff group as a `StaffGroup` of the classes `module` holds,
/// over `parts`, the parts it groups as already built.
pub(crate) fn staff_group_object<'py>(
    module: &Bound<'py, PyModule>,
    group: &music21::stream::StaffGroup,
    parts: Vec<Bound<'py, PyAny>>,
) -> PyResult<Bound<'py, PyAny>> {
    let py = module.py();
    let keywords = PyDict::new(py);
    keywords.set_item("name", group.name())?;
    keywords.set_item("abbreviation", group.abbreviation())?;
    keywords.set_item("symbol", group.symbol())?;
    let made = module
        .getattr("StaffGroup")?
        .call((pyo3::types::PyTuple::new(py, parts)?,), Some(&keywords))?;
    // Not through the constructor, which keeps what it is given as given.
    let together = group.bar_together().map(|together| together.as_str());
    made.setattr("barTogether", together)?;
    let style = made.getattr("style")?;
    crate::text::music21_style(py, &style, &group.style)?;
    // A group of a part's own staves is the one whose name is hidden, and
    // the one music21's reader leaves incomplete; one from a
    // `<part-group>` it marks complete.
    if group.name_hidden() {
        style.setattr("hideObjectOnPrint", true)?;
    } else {
        made.setattr("completeStatus", true)?;
    }
    Ok(made)
}

pyo3::create_exception!(
    music21_rs_facade,
    StaffGroupException,
    crate::spanner::SpannerException
);

/// music21's `layout.StaffGroup`: parts shown together under a bracket, a
/// brace or another symbol, and perhaps one name. It is a `Spanner` over
/// the parts.
///
/// `name` and `abbreviation` are plain attributes, as music21's are; the
/// symbol and the barring are checked as they are written.
#[pyclass(
    name = "StaffGroup",
    module = "music21.layout",
    extends = crate::spanner::Spanner,
    subclass
)]
pub struct StaffGroup {
    /// The symbol, checked by the crate's group.
    group: music21::StaffGroup,
    /// music21's `_barTogether`: as the constructor was given it, or as
    /// the setter read it.
    bar_together: Barring,
}

/// What music21 keeps as `_barTogether`: the setter's `True`, `False` or
/// `'Mensurstrich'`, or whatever word or nothing the constructor was given,
/// which it keeps unread.
enum Barring {
    Flag(bool),
    Word(String),
    Unset,
}

impl Barring {
    /// What the constructor was given, kept as given.
    fn given(value: &Bound<'_, PyAny>) -> PyResult<Self> {
        if value.is_none() {
            return Ok(Self::Unset);
        }
        if let Ok(word) = value.extract::<String>() {
            return Ok(Self::Word(word));
        }
        Ok(Self::Flag(value.is_truthy()?))
    }

    fn object(&self, py: Python<'_>) -> PyResult<Py<PyAny>> {
        Ok(match self {
            Self::Flag(flag) => flag.into_pyobject(py)?.to_owned().into_any().unbind(),
            Self::Word(word) => word.into_pyobject(py)?.into_any().unbind(),
            Self::Unset => py.None(),
        })
    }
}

#[pymethods]
impl StaffGroup {
    /// A group of nothing yet; `__init__` takes the parts.
    #[new]
    #[pyo3(signature = (*_spannedElements, **_keywords))]
    fn new(
        _spannedElements: &Bound<'_, pyo3::types::PyTuple>,
        _keywords: Option<&Bound<'_, PyDict>>,
    ) -> PyClassInitializer<Self> {
        let plain = crate::spanner::Spanner::of_kind(music21::spanner::SpannerKind::Slur);
        crate::base::built(plain).add_subclass(Self {
            group: music21::StaffGroup::new(Vec::new()),
            bar_together: Barring::Flag(true),
        })
    }

    /// The parts are joined by `Spanner.__init__`; the name is the
    /// abbreviation where there is no name. `barTogether` is read from the
    /// keywords, since one given as `None` is kept as `None`.
    #[pyo3(signature = (
        *spannedElements,
        name = None,
        abbreviation = None,
        symbol = None,
        **keywords
    ))]
    fn __init__(
        slf: &Bound<'_, Self>,
        spannedElements: &Bound<'_, pyo3::types::PyTuple>,
        name: Option<&Bound<'_, PyAny>>,
        abbreviation: Option<&Bound<'_, PyAny>>,
        symbol: Option<&Bound<'_, PyAny>>,
        keywords: Option<&Bound<'_, PyDict>>,
    ) -> PyResult<()> {
        let py = slf.py();
        let keywords = match keywords {
            Some(keywords) => keywords.copy()?,
            None => PyDict::new(py),
        };
        let barTogether = keywords.get_item("barTogether")?;
        if barTogether.is_some() {
            keywords.del_item("barTogether")?;
        }
        let mut arguments = vec![slf.clone().into_any()];
        arguments.extend(spannedElements.iter());
        py.get_type::<crate::spanner::Spanner>()
            .getattr("__init__")?
            .call(pyo3::types::PyTuple::new(py, arguments)?, Some(&keywords))?;
        let abbreviation = abbreviation
            .cloned()
            .unwrap_or_else(|| py.None().into_bound(py));
        let name = match name.filter(|name| name.is_truthy().unwrap_or(false)) {
            Some(name) => name.clone(),
            None => abbreviation.clone(),
        };
        slf.setattr("name", name)?;
        slf.setattr("abbreviation", abbreviation)?;
        Self::set_symbol(&mut slf.borrow_mut(), symbol)?;
        if let Some(given) = barTogether {
            slf.borrow_mut().bar_together = Barring::given(&given)?;
        }
        Ok(())
    }

    /// Whether the barlines run through the group: `True`, `False`, or
    /// `'Mensurstrich'`, between the staves only. `'yes'` and `'no'` are
    /// read as `True` and `False`, and `None` changes nothing.
    #[getter]
    fn get_barTogether(&self, py: Python<'_>) -> PyResult<Py<PyAny>> {
        self.bar_together.object(py)
    }

    #[setter]
    fn set_barTogether(&mut self, value: &Bound<'_, PyAny>) -> PyResult<()> {
        if value.is_none() {
            return Ok(());
        }
        let read = match value.extract::<String>() {
            Ok(word) => music21::BarTogether::from_word(&word),
            // `True` and `False`, and the numbers equal to them.
            Err(_) if value.eq(true)? => Some(music21::BarTogether::Yes),
            Err(_) if value.eq(false)? => Some(music21::BarTogether::No),
            Err(_) => None,
        };
        self.bar_together = match read {
            Some(music21::BarTogether::Yes) => Barring::Flag(true),
            Some(music21::BarTogether::No) => Barring::Flag(false),
            Some(music21::BarTogether::Mensurstrich) => Barring::Word("Mensurstrich".to_string()),
            None => {
                return Err(StaffGroupException::new_err(format!(
                    "the bar together value {} is not acceptable",
                    value.str()?
                )));
            }
        };
        Ok(())
    }

    /// What the group is drawn with: `'bracket'`, `'line'`, `'brace'` or
    /// `'square'`, in any case, or `None`.
    #[getter]
    fn get_symbol(&self) -> Option<&str> {
        self.group.symbol()
    }

    #[setter]
    fn set_symbol(&mut self, value: Option<&Bound<'_, PyAny>>) -> PyResult<()> {
        let written = match value.filter(|value| !value.is_none()) {
            Some(value) => Some(value.str()?.to_string()),
            None => None,
        };
        self.group.set_symbol(written.as_deref()).map_err(|_| {
            StaffGroupException::new_err(format!(
                "the symbol value {} is not acceptable",
                written.as_deref().unwrap_or("None")
            ))
        })
    }
}

pub(crate) fn register(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_class::<LayoutBase>()?;
    m.add_class::<StaffGroup>()?;
    m.add_class::<ScoreLayout>()?;
    m.add_class::<PageLayout>()?;
    m.add_class::<SystemLayout>()?;
    m.add_class::<StaffLayout>()?;
    Ok(())
}
