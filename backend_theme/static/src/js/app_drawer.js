/** @odoo-module **/
/**
 * Backend Theme: full-screen app drawer for Odoo Community.
 *
 * Replaces the small "apps" dropdown of the navbar by a home screen with an app search and a grid
 * of apps. Odoo Enterprise keeps its own home menu (styled by
 * the theme), so the drawer is not used there. Plain DOM on purpose: no OWL component to keep in step
 * with the web client.
 */
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";

const MODULE_NAME = "backend_theme";

// Desktop: the apps button of the navbar (and its "H" hotkey, which clicks it). On phones the
// navbar toggle opens the sidebar with the sections of the current app: it is left alone, only its
// "All Apps" button opens the drawer.
const TOGGLERS = ".o_navbar_apps_menu";
const SIDEBAR_ALL_APPS = ".o_app_menu_sidebar .o_sidebar_topbar a.btn-primary";
// Where the focus goes back when the element focused before the drawer is gone (phones: the sidebar)
const FOCUS_FALLBACK = ".o_navbar_apps_menu button, .o_main_navbar .o_menu_toggle";
// Dialogs, command palette and notifications: they must stay usable above the drawer
const MAIN_COMPONENTS = "o-main-components-container";

/** Image source of an app icon, as Odoo computes it (data URI, URL or raw base64 PNG/SVG/JPEG). */
export function iconSource(app) {
    const data = app.webIconData;
    if (!data) {
        return null;
    }
    // a URL (data: or path); raw base64 comes with its mimetype (a JPEG starts with "/9j/", not a path)
    if (data.startsWith("data:") || (!app.webIconDataMimetype && data.startsWith("/"))) {
        return data;
    }
    let mimetype = app.webIconDataMimetype;
    if (!mimetype) {
        mimetype = data.startsWith("P") ? "image/svg+xml" : "image/png"; // Odoo always sends it with raw data
    }
    return `data:${mimetype};base64,${data.replace(/\s/g, "")}`;
}

/** URL of an app, like the navbar links (Ctrl/middle click opens it in a new tab). */
export function appHref(app) {
    return `/odoo/${app.actionPath || `action-${app.actionID}`}`;
}

/** Case and accent insensitive form of a text, for the app search. */
export function normalize(text) {
    return (text || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
}

function el(tag, attrs = {}, text = null) {
    const node = document.createElement(tag);
    for (const [key, value] of Object.entries(attrs)) {
        if (value !== null && value !== undefined && value !== false) {
            node.setAttribute(key, value === true ? "" : value);
        }
    }
    if (text !== null) {
        node.textContent = text;
    }
    return node;
}

export const appDrawerService = {
    dependencies: ["menu", "ui"],
    start(env, { menu, ui }) {
        // Enterprise (web_enterprise) has its home menu, registered as a service
        const isEnterprise = registry.category("services").contains("home_menu");
        // Enterprise has its home menu; a second country theme installed by mistake must not stack a drawer
        if (isEnterprise || window.__appDrawerModule) {
            return { enabled: false, open() {}, close() {}, toggle() {} };
        }
        window.__appDrawerModule = MODULE_NAME;
        let overlay = null;
        let lastFocus = null;
        let pendingFocus = null; // where the focus goes back once a dialog that replaced the drawer is closed
        let inerted = [];

        /** Focus the element focused before the drawer, or the apps button when it is gone (or was <body>). */
        function focusBack(target) {
            const node = target && target !== document.body && document.contains(target)
                ? target
                : document.querySelector(FOCUS_FALLBACK);
            node?.focus();
        }

        /** Tab cycles inside the drawer: dialogs and notifications under it stay usable, not reachable. */
        function trapTab(ev) {
            const focusable = [...overlay.querySelectorAll("button, input, a[href]")].filter(
                (node) => !node.closest("[hidden]")
            );
            if (!focusable.length) {
                return;
            }
            const first = focusable[0];
            const last = focusable[focusable.length - 1];
            const inside = overlay.contains(document.activeElement);
            if (ev.shiftKey && (!inside || document.activeElement === first)) {
                ev.preventDefault();
                last.focus();
            } else if (!ev.shiftKey && (!inside || document.activeElement === last)) {
                ev.preventDefault();
                first.focus();
            }
        }

        function onDocumentKeydown(ev) {
            if (ev.isComposing || ev.keyCode === 229) {
                return; // an input method (e.g. Hindi phonetic typing) is composing: Escape cancels the composition
            }
            if (ev.key === "Escape") {
                ev.preventDefault();
                ev.stopPropagation();
                close();
            } else if (ev.key === "Tab") {
                trapTab(ev);
            }
        }

        function close({ restoreFocus = true } = {}) {
            if (!overlay) {
                return;
            }
            const node = overlay;
            overlay = null; // before deactivating: the active element listener must see the drawer closed
            ui.deactivateElement(node);
            node.remove();
            for (const other of inerted) {
                other.inert = false;
            }
            inerted = [];
            document.removeEventListener("keydown", onDocumentKeydown, true);
            document.body.classList.remove("app-drawer-open");
            if (restoreFocus) {
                focusBack(lastFocus);
            }
        }

        function openApp(app) {
            close();
            menu.selectMenu(app);
        }

        function render() {
            const apps = menu.getApps();
            const root = el("div", {
                class: "app-drawer",
                role: "dialog",
                "aria-modal": "true",
                "aria-label": _t("Apps"),
            });
            root.appendChild(el("div", { class: "app-drawer-band", role: "presentation" }));
            const inner = el("div", { class: "app-drawer-inner" });
            const head = el("div", { class: "app-drawer-head" });
            const closeButton = el("button", {
                type: "button",
                class: "app-drawer-close",
                "aria-label": _t("Close"),
                title: _t("Close"),
            }, "×");
            closeButton.addEventListener("click", () => close());
            head.appendChild(closeButton);
            inner.appendChild(head);

            const search = el("input", {
                type: "search",
                class: "app-drawer-search form-control",
                placeholder: _t("Search apps..."),
                "aria-label": _t("Search apps"),
                autocomplete: "off",
            });
            head.appendChild(search);
            const grid = el("div", { class: "app-drawer-grid", role: "list" });
            const tiles = [];
            for (const app of apps) {
                const item = el("div", { class: "app-drawer-item", role: "listitem" });
                const tile = el("a", {
                    class: "app-drawer-app",
                    href: appHref(app),
                    "data-menu-xmlid": app.xmlid,
                    "data-app-id": app.id,
                });
                item.appendChild(tile);
                const src = iconSource(app);
                if (src) {
                    tile.appendChild(el("img", { class: "app-drawer-icon", src, alt: "", role: "presentation" }));
                } else {
                    tile.appendChild(el("span", { class: "app-drawer-icon app-drawer-icon-text", role: "presentation" },
                        (app.name || "?").charAt(0)));
                }
                tile.appendChild(el("span", { class: "app-drawer-app-name" }, app.name));
                tile.addEventListener("click", (ev) => {
                    if (ev.ctrlKey || ev.metaKey || ev.shiftKey || ev.button === 1) {
                        return; // new tab / window: let the browser follow the link
                    }
                    ev.preventDefault();
                    openApp(app);
                });
                tiles.push({ tile, item, app, key: normalize(app.name) });
                grid.appendChild(item);
            }
            inner.appendChild(grid);
            const empty = el("p", { class: "app-drawer-empty", hidden: true }, _t("No app matches your search."));
            inner.appendChild(empty);
            root.appendChild(inner);

            const visible = () => tiles.filter((t) => !t.item.hidden);
            search.addEventListener("input", () => {
                const query = normalize(search.value.trim());
                for (const t of tiles) {
                    t.item.hidden = Boolean(query) && !t.key.includes(query);
                }
                empty.hidden = visible().length > 0;
            });
            search.addEventListener("keydown", (ev) => {
                if (ev.key === "Enter") {
                    const first = visible()[0];
                    if (first) {
                        ev.preventDefault();
                        openApp(first.app);
                    }
                } else if (ev.key === "ArrowDown") {
                    const first = visible()[0];
                    if (first) {
                        ev.preventDefault();
                        ev.stopPropagation(); // the grid handler must not move again
                        first.tile.focus();
                    }
                }
            });
            root.addEventListener("keydown", (ev) => {
                if (ev.target === search) {
                    return;
                }
                const current = visible().findIndex((t) => t.tile === document.activeElement);
                if (current < 0 || !["ArrowRight", "ArrowLeft", "ArrowDown", "ArrowUp"].includes(ev.key)) {
                    return;
                }
                const list = visible();
                const columns = Math.max(1, getComputedStyle(grid).gridTemplateColumns.split(" ").length);
                const rtl = getComputedStyle(root).direction === "rtl";
                const step = {
                    ArrowRight: rtl ? -1 : 1,
                    ArrowLeft: rtl ? 1 : -1,
                    ArrowDown: columns,
                    ArrowUp: -columns,
                }[ev.key];
                const next = list[current + step];
                ev.preventDefault();
                if (next) {
                    next.tile.focus();
                } else if (ev.key === "ArrowUp") {
                    search.focus();
                }
            });
            return { root, search };
        }

        function open() {
            if (overlay) {
                return;
            }
            pendingFocus = null;
            lastFocus = document.activeElement;
            const { root, search } = render();
            overlay = root;
            // modal: the rest of the page cannot be reached by Tab or clicks, Odoo hotkeys act on the drawer
            inerted = [...document.body.children].filter(
                (node) => !node.inert && !node.classList.contains(MAIN_COMPONENTS)
            );
            for (const node of inerted) {
                node.inert = true;
            }
            document.body.appendChild(root);
            document.body.classList.add("app-drawer-open");
            ui.activateElement(root);
            document.addEventListener("keydown", onDocumentKeydown, true);
            search.focus();
        }

        function toggle() {
            if (overlay) {
                close();
            } else {
                open();
            }
        }

        // The navbar apps button (and its "H" hotkey, which clicks it) opens the drawer instead of the dropdown
        document.addEventListener(
            "click",
            (ev) => {
                if (!(ev.target instanceof Element)) {
                    return;
                }
                const allApps = ev.target.closest(SIDEBAR_ALL_APPS);
                if (allApps) {
                    // phones: "All Apps" of the sidebar opens the drawer (the sidebar is closed first)
                    ev.preventDefault();
                    ev.stopImmediatePropagation();
                    document.querySelector(".o_app_menu_sidebar .o_sidebar_close")?.click();
                    open();
                    return;
                }
                const toggler = ev.target.closest(TOGGLERS);
                if (!toggler || (overlay && overlay.contains(toggler))) {
                    return;
                }
                ev.preventDefault();
                ev.stopImmediatePropagation();
                toggle();
            },
            true
        );
        // Leaving the page through the browser history closes the drawer
        window.addEventListener("popstate", () => close());
        // A dialog or the command palette (Ctrl+K) takes over the UI: the drawer gives way, focus stays there
        // (the dialog remembers the drawer search as the element to focus back, which is gone by then: the focus
        // goes back to where it was before the drawer once the page is the active element again)
        ui.bus.addEventListener("active-element-changed", ({ detail }) => {
            if (overlay && detail !== overlay) {
                pendingFocus = lastFocus;
                close({ restoreFocus: false });
            } else if (!overlay && pendingFocus && detail === document) {
                const target = pendingFocus;
                pendingFocus = null;
                const current = document.activeElement;
                // like Odoo: only when nothing was focused meanwhile (e.g. a form opened by the dialog keeps its field)
                if (!current || current === document.body || !document.contains(current)) {
                    focusBack(target);
                }
            }
        });

        return {
            enabled: true,
            open,
            close,
            toggle,
            get isOpen() {
                return Boolean(overlay);
            },
        };
    },
};

registry.category("services").add("app_drawer", appDrawerService);
