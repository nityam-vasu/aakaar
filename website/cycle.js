// When the moon is new or full, and whether that is an eclipse. The formulas are from "Astronomical Algorithms" by Jean
// Meeus, chapters 49 and 54, good to a few minutes for the years around ours
const getMoons = (() => {
  const { sin, cos, abs, PI } = Math;

  // The new moon number k since January 2000, or the full moon after it with k + 0.5
  const getMoon = k => {
    const T = k / 1236.85;
    const angle = (start, step, square) => (start + step * k + square * T * T) * PI / 180;
    const E = 1 - 0.002516 * T - 0.0000074 * T * T;
    const full = k % 1 !== 0;
    const sun = angle(2.5534, 29.1053567, -0.0000014);
    const moon = angle(201.5643, 385.81693528, 0.0107582);
    const F = angle(160.7108, 390.67050284, -0.0016118);
    const node = angle(124.7746, -1.56375588, 0.0020672);

    let day = 2451550.09766 + 29.530588861 * k + 0.00015437 * T * T - 0.00000015 * T ** 3;
    day += (full ? -0.40614 : -0.4072) * sin(moon) + (full ? 0.17302 : 0.17241) * E * sin(sun)
      + 0.0161 * sin(2 * moon) + 0.0104 * sin(2 * F) + 0.0074 * E * sin(moon - sun) - 0.00515 * E * sin(moon + sun)
      + 0.00208 * E * E * sin(2 * sun) - 0.00111 * sin(moon - 2 * F) - 0.00057 * sin(moon + 2 * F)
      + 0.00056 * E * sin(2 * moon + sun) - 0.00042 * sin(3 * moon) + 0.00042 * E * sin(sun + 2 * F)
      + 0.00038 * E * sin(sun - 2 * F) - 0.00024 * E * sin(2 * moon - sun) - 0.00017 * sin(node);
    // The clocks of the earth are a little behind, about 70 seconds
    const date = new Date((day - 2440587.5) * 86400000 - 70000);

    // How far the shadow passes from the middle of the earth, or the moon from the middle of the shadow
    const F1 = F - 0.02665 * PI / 180 * sin(node);
    const P = 0.207 * E * sin(sun) + 0.0024 * E * sin(2 * sun) - 0.0392 * sin(moon) + 0.0116 * sin(2 * moon)
      - 0.0073 * E * sin(moon + sun) + 0.0067 * E * sin(moon - sun) + 0.0118 * sin(2 * F1);
    const Q = 5.2207 - 0.0048 * E * cos(sun) + 0.002 * E * cos(2 * sun) - 0.3299 * cos(moon)
      - 0.006 * E * cos(moon + sun) + 0.0041 * E * cos(moon - sun);
    const distance = abs((P * cos(F1) + Q * sin(F1)) * (1 - 0.0048 * abs(cos(F1))));
    const u = 0.0059 + 0.0046 * E * cos(sun) - 0.0182 * cos(moon) + 0.0004 * cos(2 * moon) - 0.0005 * cos(sun + moon);

    // The limits are a little higher than in the book, with them the faintest eclipses from 1900 to 2200 are right too
    return { date, full, eclipse: distance < (full ? 1.5618 : 1.5463) + u };
  };

  // All of a year, by the calendar of the reader
  return year => {
    const moons = [];
    for (let k = Math.floor((year - 2000) * 12.3685) - 2; moons.length < 30; k += 0.5) {
      const moon = getMoon(k);
      if (moon.date.getFullYear() > year) break;
      if (moon.date.getFullYear() === year) moons.push(moon);
    }
    return moons;
  };
})();

// The dates of the release cycle on the page of the channels
(() => {
  const form = document.querySelector(".years");
  const dates = document.getElementById("dates");
  const [less, more] = form.querySelectorAll("button");
  const { year } = form.elements;
  const thisYear = new Date().getFullYear();
  const day = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short" });

  const add = (parent, tag, text = "", className = "") => {
    const element = parent.appendChild(document.createElement(tag));
    element.textContent = text;
    if (className) element.className = className;
    return element;
  };
  const addMoon = (parent, name) => {
    const svg = parent.appendChild(document.createElementNS("http://www.w3.org/2000/svg", "svg"));
    svg.setAttribute("class", "moon");
    svg.setAttribute("aria-hidden", "true");
    svg.appendChild(document.createElementNS(svg.namespaceURI, "use")).setAttribute("href", `#moon-${name}`);
  };

  const addYear = number => {
    const moons = getMoons(number);
    const get = (full, eclipse) => moons.filter(moon => moon.full === full && (!eclipse || moon.eclipse)).length;
    const box = add(dates, "details");
    const summary = add(box, "summary", `${number} `);
    add(summary, "span", `${moons.length} releases: ${get(true)} Stable (${get(true, true)} big), `
      + `${get(false)} Experiments (${get(false, true)} special)`);

    const table = add(box, "table");
    const head = add(add(table, "thead"), "tr");
    for (const title of ["Date", "Moon", "Channel", "Release"]) add(head, "th", title).scope = "col";
    const body = add(table, "tbody");
    for (const { date, full, eclipse } of moons) {
      const row = add(body, "tr", "", eclipse ? "eclipse" : "");
      add(row, "th", day.format(date)).scope = "row";
      const cell = add(add(row, "td"), "div");
      addMoon(cell, eclipse ? full ? "lunar" : "solar" : full ? "full" : "new");
      add(cell, "span", eclipse ? full ? "Lunar eclipse" : "Solar eclipse" : full ? "Full moon" : "New moon");
      add(row, "td", full ? "Stable" : "Experiments");
      add(add(row, "td"), "span", full ? eclipse ? "Big" : "New features" : eclipse ? "Special" : "Daring ideas",
        eclipse ? "badge" : "");
    }
  };

  const update = () => {
    if (!year.value || !year.checkValidity()) return;
    // Closed at first, and as the reader left it for the next year
    const open = dates.querySelector("details")?.open ?? false;
    dates.replaceChildren();
    addYear(year.valueAsNumber);
    dates.querySelector("details").open = open;
    less.disabled = year.value === year.min;
    more.disabled = year.value === year.max;
  };
  const step = by => {
    year.value = Math.min(Math.max((year.valueAsNumber || thisYear + 1) + by, year.min), year.max);
    update();
  };

  year.min = thisYear;
  year.max = 2100;
  year.value = thisYear + 1;
  form.addEventListener("submit", event => event.preventDefault());
  form.addEventListener("input", update);
  // Something which is not a year in the list
  year.addEventListener("change", () => year.checkValidity() && year.value || step(0));
  less.addEventListener("click", () => step(-1));
  more.addEventListener("click", () => step(1));
  form.hidden = false;
  update();
})();
