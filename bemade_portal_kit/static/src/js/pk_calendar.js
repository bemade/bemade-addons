/*
 * Task 1540 / 5200 (kit P5) — pk_calendar, the app shell's calendar
 * component. Mounted from QWeb (bemade_portal_kit.pk_calendar) with
 *   <owl-component name="bemade_portal_kit.pk_calendar" props="{...}"/>
 *
 * FullCalendar comes from Odoo's own lazy bundle ``web.fullcalendar_lib``
 * (loaded once, on mount — never a raw <script src>, never on other
 * pages). Events are fetched from props.feedUrl through pkFetch with the
 * visible range (start / end ISO) plus props.params (the page's filters).
 * An event with a ``url`` navigates; otherwise a click shows its details
 * under the calendar, from props.detailKeys [[key, label], …] read in
 * extendedProps (an optional third item "tel" / "mailto" renders the value
 * as a tap link).
 *
 * Opt-in prop ``staffColors``: a dot before each event's title in the colour
 * of its assigned person (extendedProps.staff [{id, name, color}]) — a split
 * circle for several, grey when nobody is assigned — and a legend under the
 * calendar of the people in the visible range; tapping one reloads the page
 * filtered on them (URL parameter props.assigneeParam, default
 * « assignee »), the visible date and view kept in the URL hash (pk_date,
 * pk_view). The legend's texts are props too: legendTitle, showAllLabel,
 * unassignedLabel (neutral defaults).
 *
 * Task 5655 (kit 1.23): optional props ``initialEvents`` (the feed's answer
 * for this week) and ``initialRange`` ({start, end}: Monday and the next
 * Monday, ISO dates; portal.kit._pk_calendar_initial). The first fetch of
 * exactly that range is answered from them (no request); any other range
 * is fetched. Once FullCalendar is drawn, the server's first view
 * ([data-pk-calendar-static], beside the component) is removed; it stays
 * when FullCalendar cannot load.
 *
 * Task 5655 (review): the calendar matches its first view — the user's time
 * zone (data-pk-tz on the wrap, from the server; the browser's without it),
 * the page's full locale (fr-CA: « 18 h 00 – 19 h 30 »), and a multi-day
 * event's days in the list read « 08 h 00 – », « – 16 h 00 » or « All day »,
 * as the server's list writes them.
 */
import { Component, onMounted, onWillStart, onWillUnmount, useRef, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { loadBundle } from "@web/core/assets";
import { _t } from "@web/core/l10n/translation";
import { pkFetch } from "@bemade_portal_kit/js/pk_fetch";
import { pkContactHref } from "@bemade_portal_kit/js/pk_contact_href";

const PHONE = 700;
const ASSIGNEE = "assignee";

/**
 * Task 5584 (accessibility): FullCalendar's hints (the buttons' and links'
 * titles, which name the icon buttons) and the list view's hidden column
 * headers, through _t: its bundled French locales have none, so they stayed
 * English. « $0 » is FullCalendar's placeholder (the unit, view or date).
 */
export function pkCalendarA11yOptions() {
    return {
        buttonHints: {
            prev: _t("Previous $0"),
            next: _t("Next $0"),
            today: _t("Go to today"),
        },
        viewHint: _t("$0 view"),
        navLinkHint: _t("Go to $0"),
        moreLinkHint: (count) => _t("Show %s more events", count),
        closeHint: _t("Close"),
        timeHint: _t("Time"),
        eventHint: _t("Event"),
    };
}

/**
 * Task 5584: FullCalendar draws its arrows as <span class="fc-icon"
 * role="img"> without a name (axe role-img-alt); the button around each is
 * named by its hint, so the icon is hidden from assistive technology.
 */
export function pkHideCalendarIcons(el) {
    for (const icon of el.querySelectorAll(".fc-icon")) {
        icon.removeAttribute("role");
        icon.setAttribute("aria-hidden", "true");
    }
}

/** CSS background of a staff dot: one colour, or equal conic slices. */
export function staffDotBackground(colors) {
    if (colors.length === 1) {
        return colors[0];
    }
    const step = 100 / colors.length;
    const slices = colors.map(
        (color, index) => `${color} ${(index * step).toFixed(2)}% ${((index + 1) * step).toFixed(2)}%`
    );
    return `conic-gradient(${slices.join(", ")})`;
}

/** The legend: people assigned to the given events, by name (unique). */
export function staffLegend(events) {
    const byId = new Map();
    let unassigned = false;
    for (const event of events) {
        const staff = (event.extendedProps && event.extendedProps.staff) || [];
        if (!staff.length) {
            unassigned = true;
        }
        for (const person of staff) {
            if (person.color && !byId.has(person.id)) {
                byId.set(person.id, { id: person.id, name: person.name, color: person.color });
            }
        }
    }
    const people = [...byId.values()].sort((a, b) => a.name.localeCompare(b.name));
    return { people, unassigned };
}

/** ``date``'s local calendar day as YYYY-MM-DD. */
export function pkLocalIsoDate(date) {
    const pad = (n) => String(n).padStart(2, "0");
    return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

/** Is FullCalendar's fetch range ``info`` the server's ``range``? */
export function pkSameRange(info, range) {
    return Boolean(
        range && info && info.start && info.end &&
            pkLocalIsoDate(info.start) === range.start &&
            pkLocalIsoDate(info.end) === range.end
    );
}

/** Remove the server's first view beside the calendar ``el``. */
export function pkRemoveCalendarStatic(el) {
    const wrap = el && el.closest(".o_pk_calendar_wrap");
    const node = wrap && wrap.querySelector("[data-pk-calendar-static]");
    if (node) {
        node.remove();
    }
    return Boolean(node);
}

/**
 * Task 5655: FullCalendar's locale code for the page: the page's full
 * language (``<html lang="fr-CA">`` → « fr-ca ») when it is a variant of
 * the given one (props.locale « fr »), else the given one.
 */
export function pkCalendarLocale(locale, htmlLang = document.documentElement.lang) {
    const page = (htmlLang || "").toLowerCase();
    const given = (locale || "").toLowerCase();
    if (page && (!given || page === given || page.startsWith(`${given}-`))) {
        return page;
    }
    return given || "en";
}

/**
 * Task 5655: a time as the server's first view writes it (the locale's
 * short time: « 18 h 00 » in fr-CA, « 6:00 PM » in en-US), from FullCalendar's
 * date fields (already in the calendar's time zone).
 */
export function pkCalendarTime(fields, locale) {
    const date = new Date(Date.UTC(2000, 0, 1, fields.hour, fields.minute));
    return new Intl.DateTimeFormat(locale, { timeStyle: "short", timeZone: "UTC" }).format(date);
}

/** Task 5655: FullCalendar's event time formatter (start, or start – end). */
export function pkCalendarTimeFormat(locale) {
    return (arg) => {
        const start = pkCalendarTime(arg.start, locale);
        return arg.end ? `${start} – ${pkCalendarTime(arg.end, locale)}` : start;
    };
}

export class PkCalendar extends Component {
    static template = "bemade_portal_kit.PkCalendar";
    static props = {
        feedUrl: String,
        params: { type: Object, optional: true },
        locale: { type: String, optional: true },
        detailKeys: { type: Array, optional: true },
        staffColors: { type: Boolean, optional: true },
        legendTitle: { type: String, optional: true },
        showAllLabel: { type: String, optional: true },
        unassignedLabel: { type: String, optional: true },
        assigneeParam: { type: String, optional: true },
        initialEvents: { type: Array, optional: true },
        initialRange: { type: Object, optional: true },
        "*": true,
    };

    setup() {
        this.calRef = useRef("calendar");
        this.state = useState({
            selected: null,
            error: false,
            ready: false,
            legend: { people: [], unassigned: false },
            legendReady: false,
        });
        // Task 5655: consumed by the first fetch of initialRange.
        this.initialEvents = this.props.initialEvents || null;
        this.activeStaff = new URLSearchParams(window.location.search).get(this.assigneeParam) || "";
        onWillStart(async () => {
            try {
                await loadBundle("web.fullcalendar_lib");
            } catch {
                this.state.error = true;
            }
        });
        onMounted(() => this.renderCalendar());
        onWillUnmount(() => this.calendar && this.calendar.destroy());
    }

    get errorLabel() {
        return _t("The calendar could not be loaded.");
    }

    /** The URL parameter the legend filters on (the page's filter). */
    get assigneeParam() {
        return this.props.assigneeParam || ASSIGNEE;
    }

    get legendTitle() {
        return this.props.legendTitle || _t("Assigned");
    }

    get unassignedLabel() {
        return this.props.unassignedLabel || _t("Unassigned");
    }

    get showAllLabel() {
        return this.props.showAllLabel || _t("Show all");
    }

    /** Filtered on someone who has no event in the visible range. */
    get activeMissing() {
        return this.state.legendReady && Boolean(this.activeStaff) && !this.state.legend.people.some((p) => this.isActive(p));
    }

    legendLabel(person) {
        return this.isActive(person) ? this.showAllLabel : _t("Show only %s", person.name);
    }

    isActive(person) {
        return Boolean(person) && String(person.id) === this.activeStaff;
    }

    /** The visible date / view kept across the legend's reload (hash). */
    initialPosition(views) {
        const hash = new URLSearchParams(window.location.hash.slice(1));
        const position = {};
        const date = hash.get("pk_date");
        if (date && /^\d{4}-\d{2}-\d{2}$/.test(date)) {
            position.initialDate = date;
        }
        if (views.includes(hash.get("pk_view"))) {
            position.initialView = hash.get("pk_view");
        }
        return position;
    }

    /** The user's time zone (the wrap's data-pk-tz), else the browser's. */
    get timeZone() {
        const wrap = this.calRef.el && this.calRef.el.closest("[data-pk-tz]");
        return (wrap && wrap.dataset.pkTz) || "local";
    }

    /**
     * Task 5655: a multi-day event's day in the list reads as the server's
     * first view writes it: « 08 h 00 – » (first day), « – 16 h 00 » (last
     * day), « All day » (the days between), not FullCalendar's « 8:00 - 0:00 ».
     */
    mountListTime(info) {
        const cell = info.el.querySelector(".fc-list-event-time");
        if (!cell || info.event.allDay || (info.isStart && info.isEnd)) {
            return;
        }
        const time = (date) =>
            new Intl.DateTimeFormat(this.locale, {
                timeStyle: "short",
                ...(this.timeZone === "local" ? {} : { timeZone: this.timeZone }),
            }).format(date);
        const { start, end } = info.event;
        if (info.isStart) {
            cell.textContent = `${time(start)} –`;
        } else if (info.isEnd && end) {
            cell.textContent = `– ${time(end)}`;
        } else {
            cell.textContent = this.calendar.getOption("allDayText") || _t("All day");
        }
    }

    mountStaffDot(info) {
        const staff = info.event.extendedProps.staff || [];
        const dot = document.createElement("span");
        dot.className = "o_pk_calendar_dot";
        dot.setAttribute("role", "img");
        dot.dataset.pkCalendarDot = staff.map((person) => person.id).join(",") || "none";
        const names = staff.map((person) => person.name).join(", ");
        const label = names || this.unassignedLabel;
        dot.setAttribute("aria-label", label);
        dot.title = label;
        const colors = staff.map((person) => person.color).filter(Boolean);
        if (colors.length) {
            dot.style.background = staffDotBackground(colors);
        } else {
            dot.classList.add("o_pk_calendar_dot_none");
        }
        // Replaces FullCalendar's own dot (month / list); else before the title.
        const fcDot = info.el.querySelector(".fc-daygrid-event-dot, .fc-list-event-dot");
        if (fcDot) {
            fcDot.before(dot);
        } else {
            const title = info.el.querySelector(".fc-event-title, .fc-list-event-title a");
            (title || info.el).prepend(dot);
        }
    }

    refreshLegend() {
        const view = this.calendar && this.calendar.view;
        if (!view) {
            return;
        }
        const inRange = this.calendar.getEvents().filter((event) => {
            const end = event.end || event.start;
            return event.start < view.activeEnd && end >= view.activeStart;
        });
        this.state.legend = staffLegend(inRange);
    }

    /** The page filtered on ``person`` (none, or the active one: all). */
    filterUrl(person, href = window.location.href) {
        const url = new URL(href);
        if (!person || this.isActive(person)) {
            url.searchParams.delete(this.assigneeParam);
        } else {
            url.searchParams.set(this.assigneeParam, String(person.id));
        }
        const hash = new URLSearchParams();
        hash.set("pk_date", this.calendar.formatIso(this.calendar.getDate(), true));
        hash.set("pk_view", this.calendar.view.type);
        url.hash = hash.toString();
        return url.toString();
    }

    filterOn(person) {
        window.location.assign(this.filterUrl(person));
    }

    fetchEvents(info, success, failure) {
        if (this.initialEvents && pkSameRange(info, this.props.initialRange)) {
            const events = this.initialEvents;
            this.initialEvents = null;
            success(events);
            return;
        }
        const query = new URLSearchParams({
            ...(this.props.params || {}),
            start: info.startStr,
            end: info.endStr,
        });
        pkFetch(`${this.props.feedUrl}?${query}`, { toast: false })
            .then((events) => success(events || []))
            .catch((error) => {
                this.state.error = true;
                failure(error);
            });
    }

    renderCalendar() {
        const FullCalendar = window.FullCalendar;
        if (!FullCalendar || !this.calRef.el) {
            this.state.error = true;
            return;
        }
        const phone = window.innerWidth < PHONE;
        const views = phone ? ["listWeek", "dayGridMonth"] : ["dayGridMonth", "timeGridWeek", "listWeek"];
        this.locale = pkCalendarLocale(this.props.locale);
        const staffOptions = this.props.staffColors
            ? {
                  eventsSet: () => {
                      this.state.legendReady = true;
                      this.refreshLegend();
                  },
                  ...this.initialPosition(views),
              }
            : {};
        const el = this.calRef.el;
        this.calendar = new FullCalendar.Calendar(el, {
            initialView: phone ? "listWeek" : "dayGridMonth",
            ...staffOptions,
            ...pkCalendarA11yOptions(),
            eventDidMount: (info) => {
                this.mountListTime(info);
                if (this.props.staffColors) {
                    this.mountStaffDot(info);
                }
            },
            // The toolbar is drawn again on each view / date change.
            datesSet: () => {
                pkHideCalendarIcons(el);
                if (this.props.staffColors) {
                    this.refreshLegend();
                }
            },
            locale: this.locale,
            timeZone: this.timeZone,
            eventTimeFormat: pkCalendarTimeFormat(this.locale),
            defaultRangeSeparator: " – ",
            height: "auto",
            firstDay: 1,
            headerToolbar: {
                left: "prev,next today",
                center: "title",
                right: views.join(","),
            },
            events: (info, success, failure) => this.fetchEvents(info, success, failure),
            eventClick: (info) => {
                if (info.event.url) {
                    return; // FullCalendar follows the link
                }
                info.jsEvent.preventDefault();
                this.select(info.event);
            },
        });
        this.calendar.render();
        pkHideCalendarIcons(el);
        pkRemoveCalendarStatic(el);
        this.state.ready = true;
    }

    select(event) {
        const props = event.extendedProps || {};
        const fmt = {
            dateStyle: "medium",
            timeStyle: "short",
            ...(this.timeZone === "local" ? {} : { timeZone: this.timeZone }),
        };
        const lang = document.documentElement.lang || undefined;
        const when = [event.start, event.end]
            .filter(Boolean)
            .map((date) => date.toLocaleString(lang, fmt))
            .join(" – ");
        const lines = [];
        for (const [key, label, kind] of this.props.detailKeys || []) {
            const value = props[key];
            if (value) {
                const shown = Array.isArray(value) ? value.join(", ") : String(value);
                // Task 1585: a [key, label, "tel" | "mailto"] entry is a
                // tap-to-call / tap-to-email link.
                lines.push({ key, label, value: shown, href: kind ? pkContactHref(kind, shown) : null });
            }
        }
        this.state.selected = { title: event.title, when, lines, cancelled: Boolean(props.cancelled) };
    }

    close() {
        this.state.selected = null;
    }
}

registry.category("public_components").add("bemade_portal_kit.pk_calendar", PkCalendar);
