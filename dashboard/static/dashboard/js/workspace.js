(function () {
    "use strict";

    const prefersReducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    /* ================= Mobile Sidebar Drawer ================= */
    const sidebar = document.getElementById("workspaceSidebar");
    const backdrop = document.getElementById("sidebarBackdrop");
    const menuToggle = document.getElementById("menuToggle");
    const sidebarClose = document.getElementById("sidebarClose");

    function openSidebar() {
        if (!sidebar || !backdrop) return;
        sidebar.classList.add("open");
        backdrop.classList.add("open");
        if (menuToggle) menuToggle.setAttribute("aria-expanded", "true");
    }

    function closeSidebar() {
        if (!sidebar || !backdrop) return;
        sidebar.classList.remove("open");
        backdrop.classList.remove("open");
        if (menuToggle) menuToggle.setAttribute("aria-expanded", "false");
    }

    if (menuToggle) menuToggle.addEventListener("click", openSidebar);
    if (sidebarClose) sidebarClose.addEventListener("click", closeSidebar);
    if (backdrop) backdrop.addEventListener("click", closeSidebar);
    document.addEventListener("keydown", function (e) {
        if (e.key === "Escape") closeSidebar();
    });

    /* ================= Staggered Entrance & Progress Bars ================= */
    document.querySelectorAll(".motion-stagger").forEach(function (el, idx) {
        const delay = Math.min(idx * 45, 450);
        el.style.setProperty("--stagger-delay", delay + "ms");
    });

    document.querySelectorAll("[data-progress]").forEach(function (bar) {
        const target = parseFloat(bar.getAttribute("data-progress")) || 0;
        if (prefersReducedMotion) {
            bar.style.width = target + "%";
        } else {
            bar.style.width = "0%";
            requestAnimationFrame(function () {
                setTimeout(function () {
                    bar.style.width = target + "%";
                }, 80);
            });
        }
    });

    /* ================= KPI Count-Up Animation ================= */
    function formatIndianOrIntlNumber(val, decimals) {
        return val.toLocaleString("en-IN", {
            minimumFractionDigits: decimals,
            maximumFractionDigits: decimals,
        });
    }

    function setFormattedCount(el, val, isCurrency, decimals) {
        const formatted = formatIndianOrIntlNumber(val, decimals);
        if (isCurrency && decimals === 2 && formatted.includes(".")) {
            const parts = formatted.split(".");
            el.innerHTML = "₹" + parts[0] + '<span class="decimal-part">.' + parts[1] + "</span>";
        } else if (isCurrency) {
            el.textContent = "₹" + formatted;
        } else {
            el.textContent = formatted;
        }
    }

    document.querySelectorAll("[data-countup]").forEach(function (el) {
        const target = parseFloat(el.getAttribute("data-countup"));
        if (isNaN(target)) return;
        const isCurrency = el.getAttribute("data-currency") === "true";
        const decimals = parseInt(el.getAttribute("data-decimals") || (isCurrency ? "2" : "0"), 10);

        if (prefersReducedMotion || target === 0) {
            setFormattedCount(el, target, isCurrency, decimals);
            return;
        }

        const duration = 620;
        const start = performance.now();

        function tick(now) {
            const progress = Math.min((now - start) / duration, 1);
            const eased = 1 - Math.pow(1 - progress, 3);
            const current = target * eased;
            setFormattedCount(el, current, isCurrency, decimals);
            if (progress < 1) {
                requestAnimationFrame(tick);
            } else {
                setFormattedCount(el, target, isCurrency, decimals);
            }
        }
        requestAnimationFrame(tick);
    });

    /* ================= Interactive SVG Chart Helpers ================= */
    function fmtCompactRupee(num) {
        const abs = Math.abs(num);
        const sign = num < 0 ? "-" : "";
        if (abs >= 10000000) return sign + "₹" + (abs / 10000000).toFixed(1).replace(/\.0$/, "") + "Cr";
        if (abs >= 100000) return sign + "₹" + (abs / 100000).toFixed(1).replace(/\.0$/, "") + "L";
        if (abs >= 1000) return sign + "₹" + (abs / 1000).toFixed(1).replace(/\.0$/, "") + "K";
        return sign + "₹" + Math.round(abs);
    }

    function fmtRupeeFull(num) {
        const n = Number(num) || 0;
        const sign = n < 0 ? "-" : "";
        return sign + "₹" + Math.abs(n).toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
    }

    function createSvgEl(tag, attrs) {
        const el = document.createElementNS("http://www.w3.org/2000/svg", tag);
        if (attrs) {
            Object.keys(attrs).forEach(function (k) {
                el.setAttribute(k, attrs[k]);
            });
        }
        return el;
    }

    function ensureTooltip(wrap) {
        let tip = wrap.querySelector(".chart-tooltip");
        if (!tip) {
            tip = document.createElement("div");
            tip.className = "chart-tooltip";
            wrap.appendChild(tip);
        }
        return tip;
    }

    function positionTooltip(wrap, tip, clientX, clientY) {
        const rect = wrap.getBoundingClientRect();
        let x = clientX - rect.left;
        let y = clientY - rect.top - 10;
        const pad = 75;
        if (x < pad) x = pad;
        if (x > rect.width - pad) x = rect.width - pad;
        if (y < 36) y = 36;
        tip.style.left = x + "px";
        tip.style.top = y + "px";
    }

    function buildSmoothPath(points) {
        if (points.length === 0) return "";
        if (points.length === 1) return "M " + points[0].x + " " + points[0].y;
        let d = "M " + points[0].x.toFixed(1) + " " + points[0].y.toFixed(1);
        for (let i = 0; i < points.length - 1; i++) {
            const p0 = points[i === 0 ? i : i - 1];
            const p1 = points[i];
            const p2 = points[i + 1];
            const p3 = points[i + 2 < points.length ? i + 2 : i + 1];
            const cp1x = p1.x + (p2.x - p0.x) / 6;
            const cp1y = p1.y + (p2.y - p0.y) / 6;
            const cp2x = p2.x - (p3.x - p1.x) / 6;
            const cp2y = p2.y - (p3.y - p1.y) / 6;
            d += " C " + cp1x.toFixed(1) + " " + cp1y.toFixed(1) + ", " + cp2x.toFixed(1) + " " + cp2y.toFixed(1) + ", " + p2.x.toFixed(1) + " " + p2.y.toFixed(1);
        }
        return d;
    }

    function renderRevenueAreaChart(containerId, data) {
        const wrap = document.getElementById(containerId);
        if (!wrap || !Array.isArray(data) || data.length === 0) return;

        const width = Math.max(wrap.clientWidth || 500, 320);
        const height = 215;
        const pad = { top: 18, right: 16, bottom: 28, left: 48 };
        const plotW = width - pad.left - pad.right;
        const plotH = height - pad.top - pad.bottom;

        const maxVal = Math.max.apply(null, data.map(function (d) { return Number(d.revenue) || 0; }).concat([100]));
        const yMax = Math.ceil((maxVal * 1.15) / 100) * 100;

        wrap.querySelectorAll("svg").forEach(function (s) { s.remove(); });
        const tip = ensureTooltip(wrap);

        const svg = createSvgEl("svg", {
            class: "chart-svg",
            viewBox: "0 0 " + width + " " + height,
            role: "img",
            "aria-label": "Monthly Revenue Trend chart",
        });

        const defs = createSvgEl("defs");
        const grad = createSvgEl("linearGradient", { id: containerId + "-grad", x1: "0", y1: "0", x2: "0", y2: "1" });
        grad.appendChild(createSvgEl("stop", { offset: "0%", "stop-color": "#834df9", "stop-opacity": "0.34" }));
        grad.appendChild(createSvgEl("stop", { offset: "100%", "stop-color": "#2d2787", "stop-opacity": "0.02" }));
        defs.appendChild(grad);
        svg.appendChild(defs);

        // Y-axis gridlines
        const ticks = 4;
        for (let i = 0; i <= ticks; i++) {
            const val = (yMax / ticks) * i;
            const y = pad.top + plotH - (plotH * (i / ticks));
            svg.appendChild(createSvgEl("line", {
                x1: pad.left, y1: y, x2: width - pad.right, y2: y,
                stroke: "rgba(165, 155, 252, 0.12)", "stroke-width": "1",
            }));
            const lbl = createSvgEl("text", {
                x: pad.left - 8, y: y + 4,
                "text-anchor": "end", fill: "#a59bfc", "font-size": "11",
            });
            lbl.textContent = fmtCompactRupee(val);
            svg.appendChild(lbl);
        }

        const points = data.map(function (d, idx) {
            const x = data.length === 1
                ? pad.left + plotW / 2
                : pad.left + (plotW * idx) / (data.length - 1);
            const val = Number(d.revenue) || 0;
            const y = pad.top + plotH - (plotH * (val / (yMax || 1)));
            return { x: x, y: y, item: d };
        });

        const linePath = buildSmoothPath(points);
        const areaPath = points.length > 1
            ? linePath + " L " + points[points.length - 1].x.toFixed(1) + " " + (pad.top + plotH) + " L " + points[0].x.toFixed(1) + " " + (pad.top + plotH) + " Z"
            : "";

        if (areaPath) {
            svg.appendChild(createSvgEl("path", {
                d: areaPath,
                fill: "url(#" + containerId + "-grad)",
            }));
        }

        const strokePath = createSvgEl("path", {
            d: linePath,
            fill: "none",
            stroke: "#834df9",
            "stroke-width": "2.8",
            "stroke-linecap": "round",
            "stroke-linejoin": "round",
        });
        svg.appendChild(strokePath);

        if (!prefersReducedMotion && strokePath.getTotalLength) {
            const len = strokePath.getTotalLength();
            strokePath.style.strokeDasharray = len;
            strokePath.style.strokeDashoffset = len;
            strokePath.style.animation = "ihDrawLine 0.85s cubic-bezier(0.22, 1, 0.36, 1) forwards";
        }

        const guideLine = createSvgEl("line", {
            x1: 0, y1: pad.top, x2: 0, y2: pad.top + plotH,
            stroke: "#a59bfc", "stroke-width": "1", "stroke-dasharray": "3 3",
            opacity: "0",
        });
        svg.appendChild(guideLine);

        // X-axis labels & interactive points
        const maxLabels = width < 420 ? 6 : 12;
        const step = Math.max(1, Math.ceil(data.length / maxLabels));

        points.forEach(function (pt, idx) {
            if (idx % step === 0 || idx === points.length - 1) {
                const xl = createSvgEl("text", {
                    x: pt.x, y: height - 6,
                    "text-anchor": "middle", fill: "#a59bfc", "font-size": "11",
                });
                xl.textContent = data.length > 12 ? pt.item.label : (pt.item.short_label || pt.item.label);
                svg.appendChild(xl);
            }

            const dot = createSvgEl("circle", {
                cx: pt.x, cy: pt.y, r: "4",
                fill: "#0a0a10", stroke: "#a59bfc", "stroke-width": "2.2",
            });
            svg.appendChild(dot);

            const hit = createSvgEl("circle", {
                cx: pt.x, cy: pt.y, r: "15",
                fill: "transparent", cursor: "pointer",
            });

            hit.addEventListener("mouseenter", function (e) {
                dot.setAttribute("r", "6");
                dot.setAttribute("fill", "#834df9");
                guideLine.setAttribute("x1", pt.x);
                guideLine.setAttribute("x2", pt.x);
                guideLine.setAttribute("opacity", "1");

                let deltaHtml = "";
                if (pt.item.mom_pct !== null && pt.item.mom_pct !== undefined) {
                    const up = pt.item.mom_pct >= 0;
                    deltaHtml = '<div class="chart-tooltip-delta ' + (up ? "up" : "down") + '">' +
                        (up ? "▲ +" : "▼ ") + pt.item.mom_pct + "% vs prev month</div>";
                }
                tip.innerHTML =
                    '<div class="chart-tooltip-title">' + (pt.item.full_label || pt.item.label) + "</div>" +
                    '<div class="chart-tooltip-row"><span>Revenue</span><strong>' + fmtRupeeFull(pt.item.revenue) + "</strong></div>" +
                    '<div class="chart-tooltip-row"><span>Sales</span><strong>' + pt.item.transactions + "</strong></div>" +
                    deltaHtml;
                tip.classList.add("visible");
                positionTooltip(wrap, tip, e.clientX, e.clientY);
            });
            hit.addEventListener("mousemove", function (e) {
                positionTooltip(wrap, tip, e.clientX, e.clientY);
            });
            hit.addEventListener("mouseleave", function () {
                dot.setAttribute("r", "4");
                dot.setAttribute("fill", "#0a0a10");
                guideLine.setAttribute("opacity", "0");
                tip.classList.remove("visible");
            });

            svg.appendChild(hit);
        });

        wrap.appendChild(svg);
    }

    function renderBarChart(containerId, data, options) {
        const wrap = document.getElementById(containerId);
        if (!wrap || !Array.isArray(data) || data.length === 0) return;

        const width = Math.max(wrap.clientWidth || 500, 320);
        const height = 215;
        const pad = { top: 18, right: 16, bottom: 28, left: 44 };
        const plotW = width - pad.left - pad.right;
        const plotH = height - pad.top - pad.bottom;

        const valueKey = options.valueKey;
        const values = data.map(function (d) { return Number(d[valueKey]) || 0; });
        const maxAbs = Math.max.apply(null, values.map(Math.abs).concat([options.isCurrency ? 100 : 4]));
        const yMax = options.isCurrency ? Math.ceil((maxAbs * 1.15) / 100) * 100 : Math.ceil(maxAbs * 1.15);

        wrap.querySelectorAll("svg").forEach(function (s) { s.remove(); });
        const tip = ensureTooltip(wrap);

        const svg = createSvgEl("svg", {
            class: "chart-svg",
            viewBox: "0 0 " + width + " " + height,
            role: "img",
            "aria-label": options.ariaLabel || "Bar chart",
        });

        const ticks = 4;
        for (let i = 0; i <= ticks; i++) {
            const val = (yMax / ticks) * i;
            const y = pad.top + plotH - (plotH * (i / ticks));
            svg.appendChild(createSvgEl("line", {
                x1: pad.left, y1: y, x2: width - pad.right, y2: y,
                stroke: "rgba(165, 155, 252, 0.12)", "stroke-width": "1",
            }));
            const lbl = createSvgEl("text", {
                x: pad.left - 8, y: y + 4,
                "text-anchor": "end", fill: "#a59bfc", "font-size": "11",
            });
            lbl.textContent = options.isCurrency ? fmtCompactRupee(val) : Math.round(val);
            svg.appendChild(lbl);
        }

        const slotW = plotW / data.length;
        const barW = Math.min(options.maxBarWidth || 32, Math.max(10, slotW * 0.56));
        const maxLabels = width < 420 ? 6 : 12;
        const step = Math.max(1, Math.ceil(data.length / maxLabels));

        data.forEach(function (d, idx) {
            const val = Number(d[valueKey]) || 0;
            const barH = Math.max(val !== 0 ? 4 : 0, (Math.abs(val) / (yMax || 1)) * plotH);
            const x = pad.left + slotW * idx + (slotW - barW) / 2;
            const y = pad.top + plotH - barH;
            const fillColor = typeof options.colorFn === "function" ? options.colorFn(d, val) : (options.color || "#2563eb");

            const rect = createSvgEl("rect", {
                x: x, y: y, width: barW, height: barH,
                rx: "5", ry: "5",
                fill: fillColor,
                cursor: "pointer",
            });
            if (!prefersReducedMotion) {
                rect.style.transformOrigin = (x + barW / 2) + "px " + (pad.top + plotH) + "px";
                rect.style.animation = "ihGrowBar 0.55s cubic-bezier(0.22, 1, 0.36, 1) " + Math.min(idx * 30, 300) + "ms both";
            }

            rect.addEventListener("mouseenter", function (e) {
                rect.setAttribute("opacity", "0.84");
                tip.innerHTML = options.tooltipFn(d, val);
                tip.classList.add("visible");
                positionTooltip(wrap, tip, e.clientX, e.clientY);
            });
            rect.addEventListener("mousemove", function (e) {
                positionTooltip(wrap, tip, e.clientX, e.clientY);
            });
            rect.addEventListener("mouseleave", function () {
                rect.setAttribute("opacity", "1");
                tip.classList.remove("visible");
            });
            svg.appendChild(rect);

            if (idx % step === 0 || idx === data.length - 1) {
                const xl = createSvgEl("text", {
                    x: x + barW / 2, y: height - 6,
                    "text-anchor": "middle", fill: "#a59bfc", "font-size": "11",
                });
                xl.textContent = data.length > 12 ? d.label : (d.short_label || d.label);
                svg.appendChild(xl);
            }
        });

        if (options.averageValue !== undefined && options.averageValue > 0) {
            const avgY = pad.top + plotH - (plotH * (options.averageValue / (yMax || 1)));
            svg.appendChild(createSvgEl("line", {
                x1: pad.left, y1: avgY, x2: width - pad.right, y2: avgY,
                stroke: "#a59bfc", "stroke-width": "1.2", "stroke-dasharray": "4 4", "stroke-opacity": "0.7",
            }));
            const badgeW = 78;
            const badgeX = width - pad.right - badgeW;
            svg.appendChild(createSvgEl("rect", {
                x: badgeX, y: avgY - 19, width: badgeW, height: 17,
                rx: "6", fill: "#2d2787", stroke: "#a59bfc", "stroke-opacity": "0.45",
            }));
            const avgText = createSvgEl("text", {
                x: badgeX + badgeW / 2, y: avgY - 7,
                "text-anchor": "middle", fill: "#fefefe", "font-size": "10", "font-weight": "700",
            });
            avgText.textContent = "Average " + options.averageValue;
            svg.appendChild(avgText);
        }

        wrap.appendChild(svg);
    }

    function renderCategoryDonut(containerId, categories, totalRevenue) {
        const wrap = document.getElementById(containerId);
        if (!wrap || !Array.isArray(categories) || categories.length === 0) return;

        wrap.querySelectorAll("svg").forEach(function (s) { s.remove(); });
        const tip = ensureTooltip(wrap);

        const size = 166;
        const cx = size / 2;
        const cy = size / 2;
        const radius = 58;
        const strokeW = 24;
        const circumference = 2 * Math.PI * radius;

        const svg = createSvgEl("svg", {
            viewBox: "0 0 " + size + " " + size,
            width: size,
            height: size,
            style: "display:block; margin: 0 auto;",
            role: "img",
            "aria-label": "Category revenue breakdown donut chart",
        });

        svg.appendChild(createSvgEl("circle", {
            cx: cx, cy: cy, r: radius,
            fill: "none", stroke: "rgba(165, 155, 252, 0.14)", "stroke-width": strokeW,
        }));

        let offset = 0;
        const total = categories.reduce(function (acc, c) { return acc + (Number(c.revenue) || 0); }, 0) || 1;

        categories.forEach(function (cat) {
            const val = Number(cat.revenue) || 0;
            const segLen = (val / total) * circumference;
            const circle = createSvgEl("circle", {
                cx: cx, cy: cy, r: radius,
                fill: "none",
                stroke: cat.color || "#2563eb",
                "stroke-width": strokeW,
                "stroke-dasharray": segLen.toFixed(2) + " " + circumference.toFixed(2),
                "stroke-dashoffset": (-offset).toFixed(2),
                transform: "rotate(-90 " + cx + " " + cy + ")",
                cursor: "pointer",
                style: "transition: stroke-width 0.18s ease, opacity 0.18s ease;",
            });

            circle.addEventListener("mouseenter", function (e) {
                circle.setAttribute("stroke-width", String(strokeW + 4));
                tip.innerHTML =
                    '<div class="chart-tooltip-title">' + cat.category + "</div>" +
                    '<div class="chart-tooltip-row"><span>Revenue</span><strong>' + fmtRupeeFull(cat.revenue) + "</strong></div>" +
                    '<div class="chart-tooltip-row"><span>Share</span><strong>' + cat.share + "%</strong></div>";
                tip.classList.add("visible");
                positionTooltip(wrap, tip, e.clientX, e.clientY);
            });
            circle.addEventListener("mousemove", function (e) {
                positionTooltip(wrap, tip, e.clientX, e.clientY);
            });
            circle.addEventListener("mouseleave", function () {
                circle.setAttribute("stroke-width", String(strokeW));
                tip.classList.remove("visible");
            });

            svg.appendChild(circle);
            offset += segLen;
        });

        const centerVal = createSvgEl("text", {
            x: cx, y: cy - 2,
            "text-anchor": "middle", fill: "#fefefe", "font-size": "16", "font-weight": "700",
        });
        centerVal.textContent = fmtCompactRupee(totalRevenue);
        svg.appendChild(centerVal);

        const centerSub = createSvgEl("text", {
            x: cx, y: cy + 14,
            "text-anchor": "middle", fill: "#a59bfc", "font-size": "10",
        });
        centerSub.textContent = "Total revenue";
        svg.appendChild(centerSub);

        wrap.appendChild(svg);
    }

    window.InsightHubCharts = {
        renderRevenueAreaChart: renderRevenueAreaChart,
        renderBarChart: renderBarChart,
        renderCategoryDonut: renderCategoryDonut,
        fmtRupeeFull: fmtRupeeFull,
    };
})();
