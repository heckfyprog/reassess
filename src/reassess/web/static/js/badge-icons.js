const SVG_NS = "http://www.w3.org/2000/svg";

export const BADGE_SHAPES = {
  brilliant: "circle",
  great: "circle",
  inaccuracy: "circle",
  mistake: "circle",
  blunder: "circle",
  miss: "circle",
  book: "squircle",
  tactical: "squircle",
  positional: "squircle",
  resource: "squircle",
};

function svgEl(tag, attrs = {}) {
  const node = document.createElementNS(SVG_NS, tag);
  for (const [k, v] of Object.entries(attrs)) {
    node.setAttribute(k, String(v));
  }
  return node;
}

function appendIconGlyph(svg, type) {
  const strokeBase = {
    fill: "none",
    stroke: "#ffffff",
    "stroke-width": "2",
    "stroke-linecap": "round",
    "stroke-linejoin": "round",
  };

  switch (type) {
    case "blunder": {
      svg.append(
        svgEl("path", {
          ...strokeBase,
          "stroke-width": "1.85",
          d: "M6.5 9.1a2.15 2.15 0 0 1 4.2.65c0 1.4-2.1 1.75-2.1 3.25",
        }),
        svgEl("circle", { cx: "8.6", cy: "16.8", r: "1.05", fill: "#ffffff" }),
        svgEl("path", {
          ...strokeBase,
          "stroke-width": "1.85",
          d: "M13.3 9.1a2.15 2.15 0 0 1 4.2.65c0 1.4-2.1 1.75-2.1 3.25",
        }),
        svgEl("circle", { cx: "15.4", cy: "16.8", r: "1.05", fill: "#ffffff" }),
      );
      break;
    }
    case "mistake": {
      svg.append(
        svgEl("path", {
          ...strokeBase,
          "stroke-width": "2.1",
          d: "M9.5 9.1a2.55 2.55 0 0 1 5 .8c0 1.65-2.5 2.05-2.5 3.65",
        }),
        svgEl("circle", { cx: "12", cy: "17.3", r: "1.2", fill: "#ffffff" }),
      );
      break;
    }
    case "inaccuracy": {
      svg.append(
        svgEl("path", {
          ...strokeBase,
          "stroke-width": "1.85",
          d: "M6.9 9.1a2.2 2.2 0 0 1 4.3.65c0 1.4-2.15 1.75-2.15 3.25",
        }),
        svgEl("circle", { cx: "9.05", cy: "16.8", r: "1.05", fill: "#ffffff" }),
        svgEl("path", {
          ...strokeBase,
          "stroke-width": "2.05",
          d: "M15.6 7.4 L15.6 13.3",
        }),
        svgEl("circle", { cx: "15.6", cy: "16.8", r: "1.05", fill: "#ffffff" }),
      );
      break;
    }
    case "miss": {
      svg.append(
        svgEl("path", {
          ...strokeBase,
          "stroke-width": "2.25",
          d: "M8.6 8.6 L15.4 15.4",
        }),
        svgEl("path", {
          ...strokeBase,
          "stroke-width": "2.25",
          d: "M15.4 8.6 L8.6 15.4",
        }),
      );
      break;
    }
    case "great": {
      svg.append(
        svgEl("path", {
          ...strokeBase,
          "stroke-width": "2.35",
          d: "M12 6.8 L12 13.6",
        }),
        svgEl("circle", { cx: "12", cy: "17.2", r: "1.25", fill: "#ffffff" }),
      );
      break;
    }
    case "brilliant": {
      svg.append(
        svgEl("path", {
          ...strokeBase,
          "stroke-width": "2.15",
          d: "M9.3 6.9 L9.3 13.5",
        }),
        svgEl("circle", { cx: "9.3", cy: "17.1", r: "1.1", fill: "#ffffff" }),
        svgEl("path", {
          ...strokeBase,
          "stroke-width": "2.15",
          d: "M14.7 6.9 L14.7 13.5",
        }),
        svgEl("circle", { cx: "14.7", cy: "17.1", r: "1.1", fill: "#ffffff" }),
      );
      break;
    }
    case "book": {
      svg.append(
        svgEl("path", {
          ...strokeBase,
          "stroke-width": "1.65",
          d: "M12 8.4 C10.3 7.3 8.2 7.3 6.4 8 L6.4 16.4 C8.2 15.7 10.3 15.7 12 16.8 C13.7 15.7 15.8 15.7 17.6 16.4 L17.6 8 C15.8 7.3 13.7 7.3 12 8.4 Z",
        }),
        svgEl("path", {
          ...strokeBase,
          "stroke-width": "1.65",
          d: "M12 8.4 L12 16.8",
        }),
      );
      break;
    }
    case "tactical": {
      svg.append(
        svgEl("path", {
          d: "M13.3 5.8 L7.9 12.7 L11.7 12.7 L10.7 18.2 L16.1 11.3 L12.3 11.3 Z",
          fill: "#ffffff",
          stroke: "#ffffff",
          "stroke-width": "0.8",
          "stroke-linejoin": "round",
        }),
      );
      break;
    }
    case "positional": {
      svg.append(
        svgEl("path", {
          ...strokeBase,
          "stroke-width": "1.65",
          d: "M12 5.9 L14.1 9.9 L18.1 12 L14.1 14.1 L12 18.1 L9.9 14.1 L5.9 12 L9.9 9.9 Z",
        }),
        svgEl("circle", { cx: "12", cy: "12", r: "1.3", fill: "#ffffff" }),
      );
      break;
    }
    case "resource": {
      svg.append(
        svgEl("path", {
          ...strokeBase,
          "stroke-width": "1.75",
          d: "M12 6.3 L16.9 8.2 L16.9 12.1 C16.9 15 14.8 17.1 12 18.1 C9.2 17.1 7.1 15 7.1 12.1 L7.1 8.2 Z",
        }),
      );
      break;
    }
    default:
      break;
  }
}

export function createBadgeSvg(type, { size = 24, className = "" } = {}) {
  const shape = BADGE_SHAPES[type];
  if (!shape) return null;

  const svg = svgEl("svg", {
    viewBox: "0 0 24 24",
    width: size,
    height: size,
    class: `badge-svg badge-svg--${type}${className ? ` ${className}` : ""}`,
    "aria-hidden": "true",
    focusable: "false",
  });

  if (shape === "squircle") {
    svg.appendChild(
      svgEl("rect", {
        x: "1.5",
        y: "1.5",
        width: "21",
        height: "21",
        rx: "6",
        class: "badge-svg-bg",
        stroke: "rgba(255, 255, 255, 0.88)",
        "stroke-width": "1.25",
      }),
    );
  } else {
    svg.appendChild(
      svgEl("circle", {
        cx: "12",
        cy: "12",
        r: "10.5",
        class: "badge-svg-bg",
        stroke: "rgba(255, 255, 255, 0.88)",
        "stroke-width": "1.25",
      }),
    );
  }

  appendIconGlyph(svg, type);
  return svg;
}
