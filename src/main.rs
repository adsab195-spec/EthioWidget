#![cfg_attr(all(not(debug_assertions), windows), windows_subsystem = "windows")]

mod ethiopian_date;
mod settings;

use chrono::{Datelike, Local};
use ethiopian_date::{EthioEngine, EthiopianDate};
use settings::{set_autostart, Settings};
use slint::winit_030::WinitWindowAccessor;
use slint::{Color, ComponentHandle, LogicalPosition, ModelRc, PhysicalPosition, Timer, TimerMode, VecModel};
use std::cell::{Cell, RefCell};
use std::rc::Rc;
use std::time::Duration;

slint::include_modules!();

fn today() -> EthiopianDate {
    let n = Local::now();
    EthioEngine::from_gregorian(n.year(), n.month() as i32, n.day() as i32)
}

fn parse_hex(s: &str) -> Option<Color> {
    let h = s.trim().trim_start_matches('#');
    if h.len() != 6 {
        return None;
    }
    let v = u32::from_str_radix(h, 16).ok()?;
    Some(Color::from_rgb_u8((v >> 16) as u8, (v >> 8) as u8, v as u8))
}

fn to_cfg(s: &Settings) -> Cfg {
    Cfg {
        theme: s.theme, glass: s.glass, blur: s.blur, opacity: s.opacity, scale: s.scale,
        cl: s.cl, cr: s.cr, ct: s.ct, cb: s.cb, radius: s.radius,
        fs_num: s.fs_num, fs_name: s.fs_name, fs_month: s.fs_month, fs_year: s.fs_year,
        c_num: s.c_num.as_str().into(), c_name: s.c_name.as_str().into(),
        c_month: s.c_month.as_str().into(), c_year: s.c_year.as_str().into(),
        lock: s.lock, startup: s.startup, style: s.style,
    }
}

fn from_cfg(c: &Cfg, old: &Settings) -> Settings {
    Settings {
        ver: old.ver,
        theme: c.theme, glass: c.glass, blur: c.blur, opacity: c.opacity, scale: c.scale,
        cl: c.cl, cr: c.cr, ct: c.ct, cb: c.cb, radius: c.radius,
        fs_num: c.fs_num, fs_name: c.fs_name, fs_month: c.fs_month, fs_year: c.fs_year,
        c_num: c.c_num.to_string(), c_name: c.c_name.to_string(),
        c_month: c.c_month.to_string(), c_year: c.c_year.to_string(),
        lock: c.lock, startup: c.startup, style: c.style,
        has_pos: old.has_pos, x: old.x, y: old.y,
    }
}

/// Native OS glass: blur-behind (Windows; Acrylic turns flat grey when the window is unfocused), NSVisualEffectView (macOS). Linux: compositor decides.
fn apply_glass(win: &slint::Window, s: &Settings) {
    let h = win.window_handle();
    #[cfg(windows)]
    {
        let _ = window_vibrancy::clear_blur(&h);
        if s.glass {
            let _ = window_vibrancy::apply_blur(&h, Some((15, 18, 30, s.blur.clamp(1.0, 255.0) as u8)));
        }
    }
    #[cfg(target_os = "macos")]
    {
        let _ = window_vibrancy::clear_vibrancy(&h);
        if s.glass {
            let _ = window_vibrancy::apply_vibrancy(&h, window_vibrancy::NSVisualEffectMaterial::HudWindow, None, None);
        }
    }
    #[cfg(not(any(windows, target_os = "macos")))]
    let _ = (&h, s);
}

fn apply(w: &WidgetWindow, s: &Settings) {
    w.set_cfg(to_cfg(s));
    w.set_c_num(parse_hex(&s.c_num).unwrap_or(Color::from_rgb_u8(255, 255, 255)));
    w.set_c_name(parse_hex(&s.c_name).unwrap_or(Color::from_rgb_u8(127, 178, 255)));
    w.set_c_month(parse_hex(&s.c_month).unwrap_or(Color::from_rgb_u8(255, 255, 255)));
    w.set_c_year(parse_hex(&s.c_year).unwrap_or(Color::from_rgb_u8(181, 185, 194)));
    apply_glass(w.window(), s);
}

fn refresh_date(w: &WidgetWindow) {
    let d = today();
    w.set_day_num(d.day.to_string().into());
    w.set_day_name(EthioEngine::DOW_AM[d.dow].into());
    w.set_month(d.month_name.into());
    w.set_year(d.year.to_string().into());
}

fn fill_cal(c: &CalendarWindow, ey: i32, em: usize, t: &EthiopianDate) {
    let start = EthioEngine::month_start_dow(ey, em) as i32;
    let n = EthioEngine::days_in_month(ey, em);
    let hol = EthioEngine::get_holidays_for_year(ey);
    let mut cells = Vec::with_capacity(42);
    let mut sum: Vec<String> = Vec::new();
    for i in 0..42 {
        let d = i - start + 1;
        if d < 1 || d > n {
            cells.push(CalCell { text: "".into(), today: false, holiday: false, empty: true });
            continue;
        }
        let name = hol.get(&(em, d));
        if let Some(nm) = name {
            sum.push(format!("{} {} - {}", d, EthioEngine::MONTH_AM[em - 1], nm));
        }
        cells.push(CalCell {
            text: d.to_string().into(),
            today: ey == t.year && em == t.month && d == t.day,
            holiday: name.is_some(),
            empty: false,
        });
    }
    c.set_heading(format!("{} {}", EthioEngine::MONTH_AM[em - 1], ey).into());
    c.set_cells(ModelRc::new(VecModel::from(cells)));
    c.set_summary(sum.join("  •  ").into());
}

fn set_theme(s: &SettingsWindow, c: &CalendarWindow, t: i32) {
    s.global::<Th>().set_theme(t);
    c.global::<Th>().set_theme(t);
}

/// Attach a popup to the widget: above it (or below if no room), clamped to the monitor.
fn place(popup: &slint::Window, w: &slint::Window) {
    let (wp, ws, ps) = (w.position(), w.size(), popup.size());
    let gap = (8.0 * w.scale_factor()) as i32;
    let (mx, my, mw, mh) = match w.with_winit_window(|ww| ww.current_monitor()).flatten() {
        Some(m) => (m.position().x, m.position().y, m.size().width as i32, m.size().height as i32),
        None => (0, 0, 1920, 1080),
    };
    let (ww_, wh, pw, ph) = (ws.width as i32, ws.height as i32, ps.width as i32, ps.height as i32);
    let mut x = if wp.x + ww_ / 2 > mx + mw / 2 { wp.x + ww_ - pw } else { wp.x };
    let mut y = wp.y - ph - gap;
    if y < my {
        y = wp.y + wh + gap;
    }
    x = x.clamp(mx, (mx + mw - pw).max(mx));
    y = y.clamp(my, (my + mh - ph).max(my));
    popup.set_position(PhysicalPosition::new(x, y));
}

fn align(w: &WidgetWindow, corner: i32) {
    let mon = w.window().with_winit_window(|ww| ww.current_monitor()).flatten();
    if let Some(m) = mon {
        let (ms, mp) = (m.size(), m.position());
        let sz = w.window().size();
        let sf = w.window().scale_factor();
        let mg = (24.0 * sf) as i32;
        let x = if corner % 2 == 0 { mp.x + mg } else { mp.x + ms.width as i32 - sz.width as i32 - mg };
        let y = if corner < 2 {
            mp.y + mg
        } else {
            mp.y + ms.height as i32 - sz.height as i32 - mg - (48.0 * sf) as i32
        };
        w.window().set_position(PhysicalPosition::new(x, y));
    }
}

#[cfg(not(target_os = "linux"))]
fn make_tray(ws: slint::Weak<WidgetWindow>) -> Option<tray_icon::TrayIcon> {
    use tray_icon::menu::{Menu, MenuEvent, MenuItem, PredefinedMenuItem};
    use tray_icon::{Icon, TrayIconBuilder};
    let img = image::load_from_memory(include_bytes!("../app.ico")).ok()?.into_rgba8();
    let (w, h) = img.dimensions();
    let icon = Icon::from_rgba(img.into_raw(), w, h).ok()?;
    let m_cal = MenuItem::new("Calendar", true, None);
    let m_set = MenuItem::new("Settings", true, None);
    let m_quit = MenuItem::new("Quit", true, None);
    let menu = Menu::new();
    menu.append_items(&[&m_cal, &m_set, &PredefinedMenuItem::separator(), &m_quit]).ok()?;
    let (id_cal, id_set, id_quit) = (m_cal.id().clone(), m_set.id().clone(), m_quit.id().clone());
    MenuEvent::set_event_handler(Some(move |e: MenuEvent| {
        if e.id == id_cal {
            let _ = ws.upgrade_in_event_loop(|w| w.invoke_toggle_calendar());
        } else if e.id == id_set {
            let _ = ws.upgrade_in_event_loop(|w| w.invoke_open_settings());
        } else if e.id == id_quit {
            let _ = slint::quit_event_loop();
        }
    }));
    TrayIconBuilder::new().with_menu(Box::new(menu)).with_tooltip("EthioWidget").with_icon(icon).build().ok()
}

fn main() -> Result<(), slint::PlatformError> {
    // Fonts are embedded via `import` lines at the top of ui/app.slint

    let st = Rc::new(RefCell::new(Settings::load()));
    let widget = WidgetWindow::new()?;
    let settings = SettingsWindow::new()?;
    let cal = CalendarWindow::new()?;
    let view = Rc::new(Cell::new((1i32, 1usize)));

    settings.set_cfg(to_cfg(&st.borrow()));
    refresh_date(&widget);
    widget.set_cfg(to_cfg(&st.borrow()));
    if st.borrow().has_pos {
        let s = st.borrow();
        widget.window().set_position(PhysicalPosition::new(s.x, s.y));
    }
    widget.show()?;
    apply(&widget, &st.borrow());
    set_theme(&settings, &cal, st.borrow().theme);
    if !st.borrow().has_pos {
        align(&widget, 3);
    }

    // drag (popups follow the widget)
    {
        let (w, st, c, se) = (widget.as_weak(), st.clone(), cal.as_weak(), settings.as_weak());
        widget.on_drag_move(move |dx, dy| {
            if st.borrow().lock {
                return;
            }
            let w = w.unwrap();
            let sf = w.window().scale_factor();
            let p = w.window().position().to_logical(sf);
            w.window().set_position(LogicalPosition::new(p.x + dx, p.y + dy));
            let (c, se) = (c.unwrap(), se.unwrap());
            if c.window().is_visible() {
                place(c.window(), w.window());
            }
            if se.window().is_visible() {
                place(se.window(), w.window());
            }
        });
    }
    {
        let (w, st) = (widget.as_weak(), st.clone());
        widget.on_drag_end(move || {
            let p = w.unwrap().window().position();
            let mut s = st.borrow_mut();
            if s.lock || (s.has_pos && s.x == p.x && s.y == p.y) {
                return;
            }
            s.has_pos = true;
            s.x = p.x;
            s.y = p.y;
            s.save();
        });
    }

    // double-click toggles Settings, right-click toggles Calendar
    {
        let (w, se) = (widget.as_weak(), settings.as_weak());
        widget.on_open_settings(move || {
            let (w, se) = (w.unwrap(), se.unwrap());
            if se.window().is_visible() {
                let _ = se.hide();
            } else {
                let _ = se.show();
                place(se.window(), w.window());
            }
        });
    }
    {
        let (w, c, v) = (widget.as_weak(), cal.as_weak(), view.clone());
        widget.on_toggle_calendar(move || {
            let (w, c) = (w.unwrap(), c.unwrap());
            if c.window().is_visible() {
                let _ = c.hide();
            } else {
                let t = today();
                v.set((t.year, t.month));
                fill_cal(&c, t.year, t.month, &t);
                let _ = c.show();
                place(c.window(), w.window());
            }
        });
    }
    {
        let (c, v) = (cal.as_weak(), view.clone());
        cal.on_prev(move || {
            let (y, m) = v.get();
            let n = if m == 1 { (y - 1, 13) } else { (y, m - 1) };
            v.set(n);
            fill_cal(&c.unwrap(), n.0, n.1, &today());
        });
    }
    {
        let (c, v) = (cal.as_weak(), view.clone());
        cal.on_next(move || {
            let (y, m) = v.get();
            let n = if m == 13 { (y + 1, 1) } else { (y, m + 1) };
            v.set(n);
            fill_cal(&c.unwrap(), n.0, n.1, &today());
        });
    }

    // settings changes
    {
        let (w, s, st, c) = (widget.as_weak(), settings.as_weak(), st.clone(), cal.as_weak());
        settings.on_changed(move || {
            let sw = s.unwrap();
            let new = from_cfg(&sw.get_cfg(), &st.borrow());
            set_theme(&sw, &c.unwrap(), new.theme);
            let startup_changed = new.startup != st.borrow().startup;
            apply(&w.unwrap(), &new);
            new.save();
            if startup_changed {
                set_autostart(new.startup);
            }
            *st.borrow_mut() = new;
        });
    }
    {
        let w = widget.as_weak();
        settings.on_align(move |c| {
            let w = w.unwrap();
            align(&w, c);
        });
    }
    settings.on_quit(|| {
        let _ = slint::quit_event_loop();
    });

    #[cfg(not(target_os = "linux"))]
    let _tray = make_tray(widget.as_weak());

    // One wake-up per minute: keeps the date correct across midnight, 0% CPU otherwise.
    let timer = Timer::default();
    {
        let w = widget.as_weak();
        timer.start(TimerMode::Repeated, Duration::from_secs(60), move || {
            if let Some(w) = w.upgrade() {
                refresh_date(&w);
            }
        });
    }

    slint::run_event_loop_until_quit()?;
    Ok(())
}
