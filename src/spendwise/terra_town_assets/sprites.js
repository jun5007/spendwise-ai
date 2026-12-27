/* Original sprite sheets for the neighborhood. All dimensions are logical pixels. */
const townLifeFace = [
  "    XXXXXXX",
  "   XhhhhhhhX",
  "  XhhHhhhhhXX",
  "  XhhhdsssssX",
  "  XhhdslllllX",
  "  XhdssllXlsX",
  "   XdslllllslX",
  "   XddsssllsX",
  "    XddssssX",
  "     XdddXX",
  "      XdsX",
];

const townLifeHair = {
  wave: [
    "       XX", "    XXXhhXX", "   XhHHhhhhXX", "  XhHHhhHhhhhX",
    "  XhhhXXhhXXX", "   XhhX XX", "   XhX",
  ],
  bun: [
    "  XXX", " XhHhX XXXX", " XhhhXXhHHhXX", "  XXhhhHhhhhX",
    "   XhhhhhhXXX", "   XhhXX", "   XhX",
  ],
  scarf: [
    "     XXXXX", "   XXAAAAAXX", "  XAAaaAAaaAX", "  XAAwAAwAAAX",
    " XaAXXXXXXXX", " XAaX", "  XaX",
  ],
  chef: [
    "   XXX XXX", "  XwwAXwwwXX", " XwwwwwwwwwwX", " XAwAwwAwwwAX",
    "  XAAAAAAAAAX", "   XwwwwwwwX", "   XXXXXXXX",
  ],
  bob: [
    "     XXXXX", "   XXhhHhhXX", "  XhhHHhhhhX", "  XhHhhhhhhhX",
    "  XhhhhhhXXX", "  XhhhX", "  XhhX", "  XhhX", "   XhX",
  ],
  curls: [
    "     XX  XX", "   XXhhXXhhX", "  XhhhHHhhhhX", "  XhHhhhhhHhhX",
    "   XhhhXXhhXX", "   XhhX XX", "    XX",
  ],
  cap: [
    "", "     XXXXX", "   XXAAAAaXX", "  XAAaaAAAAAX",
    "  XAAAAAAAAAXXX", "   XXXXXXXXXXXX", "   XhhX",
  ],
  bucket: [
    "     XXXXX", "    XAAAAAX", "   XAAaaAAAX", "   XAAAAAAAX",
    "  XaaaaaaaaaX", " XAAAAAAAAAAAX", " XXXXXXXXXXXXX",
  ],
  band: [
    "     XXXX", "   XXhhHhXX", "  XhhhhHhhhhX", "  XhhHhhhhhX",
    " XXAAAAAAAAAX", " XaaXXXXXXX", "  XaX",
  ],
  knit: [
    "      XXX", "    XXaaAXX", "   XAaAaAaAX", "  XAaAaAaAaAX",
    "  XAAAAAAAAAX", "   XaaaaaaaaX", "   XXXXXXXXX",
  ],
};

const townLifeCoat = [
  "    XXXXX", "  XXsswssXX", " XcccsssccCX", " XccccwcccCX",
  "XccccccccccX", "XcCcccccccCX", "XcCccccccCCX", "XccccccccccX",
  "XccccccccccX", "XcCcccccCccX", " XCCCCCCCCX", "  XXXXXXXXX",
];

// Skin, hair and clothing colors are chosen as ramps for a limited-palette sprite.
const townLifeSkins = {
  apricot: ["#ad6d50", "#dfa17c", "#f0ba91"],
  tan: ["#945b48", "#c58364", "#dea581"],
  brown: ["#754b45", "#a96d51", "#c88a62"],
  rose: ["#bb8068", "#e5a990", "#f3c6a5"],
};
const townLifeHairs = {
  ink: ["#263a3d", "#3e5756"],
  chestnut: ["#633f36", "#895642"],
  dark: ["#37363d", "#534850"],
  ash: ["#697673", "#9aaba3"],
  plum: ["#533c48", "#765161"],
};
const townLifeClothes = {
  tide: ["#258d83", "#206761", "#80c6a6", "#254c55", "#426979", "#e1b876", "#af7545"],
  oat: ["#e2b78a", "#b37b5d", "#f4dca2", "#485d65", "#637a77", "#b15f4e", "#844c45"],
  pine: ["#6b8d67", "#4c7058", "#abb77e", "#354e55", "#51676c", "#d5ad6c", "#ab7b53"],
  milk: ["#eee4c7", "#c2bda3", "#fff4da", "#425466", "#596a81", "#ebe1c7", "#b4bfad"],
  lilac: ["#a188ac", "#785e83", "#c4abc1", "#455267", "#687286", "#e2ba86", "#b08363"],
  rust: ["#bd7658", "#90533f", "#d59d72", "#405763", "#64737b", "#ecbd73", "#b48852"],
  navy: ["#536d85", "#3f536d", "#8594a2", "#364657", "#556274", "#526a83", "#324b63"],
  fern: ["#82a977", "#5e8569", "#b1c889", "#495f58", "#647771", "#c59e69", "#95714e"],
  berry: ["#b27c88", "#895c71", "#d9a1a0", "#46576e", "#657287", "#e3bb9a", "#b58774"],
  mustard: ["#d2a557", "#a67c47", "#edcb81", "#455b72", "#687b8a", "#9a6955", "#7d5346"],
  denim: ["#698fa0", "#4c7184", "#9bb6b6", "#4b5967", "#6d7379", "#b96f56", "#8e5246"],
};

function townLifeOutfit(skin, hair, cloth, style, uniform, detail) {
  const [d, s, l] = townLifeSkins[skin];
  const [h, H] = townLifeHairs[hair];
  const [c, C, shine, pants, denim, A, a] = townLifeClothes[cloth];
  return { X: "#27393e", d, s, l, h, H, c, C, shine, pants, denim, A, a,
    w: "#f4e8c9", sole: "#d6c7a6", style, uniform, detail };
}

const townLifeCast = {
  player: townLifeOutfit("apricot", "ink", "tide", "wave", "jacket", "pack"),
  neighbor: townLifeOutfit("tan", "ash", "berry", "bob", "cardigan", "glasses"),
  barista: townLifeOutfit("brown", "dark", "oat", "bun", "apron", "earring"),
  cook: townLifeOutfit("tan", "chestnut", "milk", "chef", "chef", "moustache"),
  vendor: townLifeOutfit("tan", "ink", "pine", "scarf", "apron", "pencil"),
  clerk: townLifeOutfit("rose", "plum", "lilac", "bob", "vest", "earring"),
  student: townLifeOutfit("brown", "dark", "mustard", "curls", "pullover", "glasses"),
  conductor: townLifeOutfit("apricot", "ash", "navy", "cap", "uniform", "badge"),
  gardener: townLifeOutfit("brown", "ash", "fern", "bucket", "overall", "scarf"),
  maker: townLifeOutfit("rose", "chestnut", "rust", "band", "overall", "pencil"),
  courier: townLifeOutfit("tan", "dark", "denim", "cap", "vest", "pack"),
  walker: townLifeOutfit("rose", "chestnut", "berry", "knit", "cardigan", "scarf"),
};

const townLifeStages = {
  home:    { host: "neighbor", hostX: 260, guest: "walker",  guestRight: true,  free: "pencil" },
  cafe:    { host: "barista",  hostX: 265, guest: "student", guestRight: false, free: "bottle" },
  diner:   { host: "cook",     hostX: 270, guest: "courier", guestRight: true,  free: "bowl" },
  market:  { host: "vendor",   hostX: 266, guest: "walker",  guestRight: false, free: "basket" },
  shop:    { host: "clerk",    hostX: 263, guest: "courier", guestRight: true,  free: "bag" },
  campus:  { host: "student",  hostX: 258, guest: "maker",   guestRight: false, free: "book" },
  transit: { host: "conductor",hostX: 271, guest: "courier", guestRight: true,  free: "bag" },
  park:    { host: "gardener", hostX: 260, guest: "walker",  guestRight: false, free: "bottle" },
  workshop:{ host: "maker",    hostX: 267, guest: "student", guestRight: true,  free: "tool" },
};

const townLifeObjectColors = {
  X: "#324449", D: "#8b6550", B: "#c6996c", F: "#e1bd89", C: "#f7e7bf",
  W: "#f3edd6", V: "#688497", N: "#415b72", T: "#458c84", M: "#8dbca5",
  G: "#659560", L: "#aac879", Y: "#edc369", O: "#ce8957", R: "#be6155",
  P: "#996d86", S: "#b7c6c1",
};

// Rows are drawn as runs of square pixels. Every prop shares a bottom anchor.
const townLifeThings = {
  basket: ["   XXX", "  XD DX", "  XD DX", "XXXXXXXXX", "XFBFBFBFX", " XDBDBDX", " XBBBBBX", "  XXXXX"],
  produce: ["    XG", "   GXL", " XXRXXX", "XRORYRRX", "XRYORRRX", " XRRRRX", "  XXXX"],
  cup: ["  XXXXXX", " XWWWWWX", " XCCCCXXX", "  XRROXWX", "  XRRRXX", "  XOOOX", "   XXX"],
  bread: ["   XXXXX", " XXFFBFFX", "XFBFFBDDFX", "XFFBFFBBFX", " XBBBBBBX", "  XXXXXX"],
  bowl: ["   GGRO", "  RYRYGR", "XXXXXXXXXX", "XCCCCCCCCX", " XTTMTTTX", "  XTTTTX", "   XXXX"],
  umbrella: ["     X", "   XXRXX", " XXORRRPXX", "XOOORRRPPPX", "XX XXX X XX", "     X", "     X", "    XX"],
  ticket: ["      XX", "    XXVCX", "  XXWCVCX", "XXWCCCXWXX", "XWCCCXNXX", " XCXXVXX", "  XX"],
  parcel: ["   XXXXX", " XXBBFFBXX", "XFFFBFFBBX", "XBBBDFFDBX", "XBBBDFDDBX", "XFBBDDDDBX", " XXBBBBXX", "   XXXX"],
  book: ["  XXXXXXX", " XXMWWWWX", " XTTXXXWX", " XTTMTTXX", " XTTMTTX", " XTTTTTX", "  XXXXXX"],
  tool: [" XX   XX", "XVSX XSVX", "XVVXXXVVX", " XVVSVVX", "   XVVX", "  XVVX", " XVVX", "XSVX", " XX"],
  ball: ["  XXXX", " XWWNNX", "XWNWWWNX", "XNWWNNWX", "XWWNNNWX", " XNWWWX", "  XXXX"],
  seed: ["   GGG  L", "   GLGGLL", "    GGLL", "     G", " XXXXXXX", " XOOOROX", "  XOROX", "  XXXXX"],
  bag: ["   XXX", "  XD DX", "  XD DX", " XXXXXXX", " XBBFBBX", " XBBFFBX", " XBDBBDX", " XXXXXX"],
  bottle: ["  XXXX", "  XNNX", "  XMMX", " XMSMTX", " XMSMTX", " XWCCWX", " XWCCWX", " XMTTTX", "  XXXX"],
  lamp: ["   XXX", "  XVSVX", "  XVSVX", " XXXXXXX", " XYCCCYX", " XYCWCYX", " XVYYYSX", " XXXXXXX"],
  pencil: ["      XX", "     XCCX", "    XOXX", "   XYOX", "  XYOX", " XFXX", " XX"],
  coin: [" XXX", "XYFCX", "XYFYX", " XOX", "  X"],
  wallet: ["  XXXXXXX", " XDBBBBDX", " XFBBBBBX", " XBDDXFFX", " XBBBBDDX", "  XXXXXX"],
};

function townLifeStamp(ctx, rows, colors, x, y) {
  for (let row = 0; row < rows.length; row += 1) {
    const line = rows[row];
    for (let i = 0; i < line.length;) {
      const mark = line[i];
      let end = i + 1;
      while (end < line.length && line[end] === mark) end += 1;
      if (mark !== " ") {
        ctx.fillStyle = colors[mark];
        ctx.fillRect(x + i, y + row, end - i, 1);
      }
      i = end;
    }
  }
}

function townLifeItem(ctx, name, x, y, mirror = false) {
  const rows = townLifeThings[name] || townLifeThings.bag;
  const width = rows.reduce((max, row) => Math.max(max, row.length), 0);
  ctx.save();
  ctx.translate(Math.round(x), Math.round(y));
  if (mirror) ctx.scale(-1, 1);
  townLifeStamp(ctx, rows, townLifeObjectColors, -Math.floor(width / 2), -rows.length);
  ctx.restore();
}

function townLifeRect(ctx, color, x, y, width, height) {
  ctx.fillStyle = color;
  ctx.fillRect(x, y, width, height);
}

function townLifeShadow(ctx, x, y, radius, dark) {
  const color = dark ? "rgba(23,34,46,0.32)" : "rgba(49,52,40,0.18)";
  townLifeRect(ctx, color, x - radius + 3, y, radius * 2 - 6, 1);
  townLifeRect(ctx, color, x - radius, y + 1, radius * 2, 1);
  townLifeRect(ctx, color, x - radius + 2, y + 2, radius * 2 - 4, 1);
}

// The two shoe positions are authored separately so the trailing knee bends.
const townLifeSteps = [
  [-3, 2, 0, 0], [-3, 3, 0, 1], [-1, 2, 0, 2], [0, 0, 0, 1],
  [2, -2, 0, 0], [3, -3, 1, 0], [2, -2, 2, 0], [0, 0, 1, 0],
];

function townLifeLeg(ctx, p, hip, shift, raised, far) {
  const knee = hip + Math.round(shift * 0.45);
  const shoe = hip + shift;
  const lean = Math.min(knee, shoe);
  const top = -5 - raised;
  townLifeRect(ctx, p.X, hip - 2, -11, 5, 5);
  townLifeRect(ctx, far ? p.pants : p.denim, hip - 1, -11, 3, 5);
  townLifeRect(ctx, p.X, knee - 2, -8, 5, 4);
  townLifeRect(ctx, p.pants, knee - 1, -8, 3, 4);
  townLifeRect(ctx, p.X, lean - 2, top, 4 + Math.abs(knee - shoe), 4);
  townLifeRect(ctx, far ? p.pants : p.denim, shoe - 1, top, 2, 2);
  townLifeRect(ctx, p.X, shoe - 2, -3 - raised, 5, 3);
  townLifeRect(ctx, p.X, shoe - 1, -2 - raised, 6, 2);
  townLifeRect(ctx, far ? p.sole : p.w, shoe - 1, -2 - raised, 4, 1);
}

function townLifePack(ctx, p) {
  townLifeRect(ctx, p.X, -8, -21, 5, 2);
  townLifeRect(ctx, p.X, -9, -19, 7, 9);
  townLifeRect(ctx, p.X, -8, -10, 5, 1);
  townLifeRect(ctx, p.a, -8, -19, 5, 8);
  townLifeRect(ctx, p.A, -8, -18, 3, 3);
  townLifeRect(ctx, p.w, -7, -15, 2, 1);
  townLifeRect(ctx, p.A, -8, -13, 2, 1);
}

function townLifeClothing(ctx, p) {
  const rect = (color, x, y, w, h) => townLifeRect(ctx, color, x, y, w, h);
  townLifeStamp(ctx, townLifeCoat, p, -6, -22);
  switch (p.uniform) {
    case "jacket":
      rect(p.shine, -4, -20, 2, 2);
      rect(p.shine, 1, -20, 3, 1);
      rect(p.C, 1, -18, 1, 6);
      rect(p.w, 1, -18, 1, 2);
      rect(p.A, -4, -19, 1, 4);
      rect(p.A, -3, -15, 1, 3);
      rect(p.shine, 3, -16, 2, 1);
      break;
    case "apron":
    case "chef":
      rect(p.a, -3, -21, 2, 5);
      rect(p.a, 4, -21, 1, 5);
      rect(p.A, -2, -18, 6, 7);
      rect(p.A, -4, -14, 9, 4);
      rect(p.a, -4, -11, 9, 1);
      rect(p.w, 0, -15, 3, 1);
      rect(p.a, 0, -14, 3, 2);
      if (p.uniform === "chef") {
        rect(p.pants, -4, -15, 9, 1);
        rect(p.X, 0, -18, 1, 1);
        rect(p.X, 2, -18, 1, 1);
      }
      break;
    case "overall":
      rect(p.pants, -3, -21, 2, 5);
      rect(p.pants, 3, -21, 1, 5);
      rect(p.pants, -3, -17, 8, 7);
      rect(p.denim, -2, -16, 5, 4);
      rect(p.A, -2, -17, 1, 1);
      rect(p.A, 3, -17, 1, 1);
      rect(p.w, 0, -15, 3, 1);
      break;
    case "uniform":
      rect(p.w, -2, -21, 5, 3);
      rect(p.C, 0, -20, 2, 5);
      rect(p.A, -4, -19, 2, 1);
      rect("#f1c96d", 3, -17, 2, 2);
      rect(p.C, -4, -13, 9, 1);
      rect(p.w, 0, -13, 2, 1);
      break;
    case "pullover":
      rect(p.w, -3, -21, 6, 1);
      rect(p.a, 3, -20, 2, 3);
      rect(p.a, 1, -17, 3, 2);
      rect(p.a, -1, -15, 3, 2);
      rect(p.A, -4, -14, 4, 3);
      break;
    case "cardigan":
      rect(p.shine, -3, -20, 2, 3);
      rect(p.shine, 1, -18, 1, 6);
      rect(p.w, 2, -16, 1, 1);
      rect(p.w, 2, -13, 1, 1);
      break;
    case "vest":
      rect(p.w, -1, -20, 4, 3);
      rect(p.C, -4, -18, 3, 5);
      rect(p.C, 3, -18, 2, 5);
      rect(p.w, 2, -17, 3, 1);
      break;
  }
}

function townLifeArm(ctx, p, pose, swing) {
  const rect = (color, x, y, w, h) => townLifeRect(ctx, color, x, y, w, h);
  if (pose === "reach" || pose === "carry") {
    const reach = pose === "reach" ? 2 : 0;
    rect(p.X, 1, -20, 5, 6);
    rect(p.c, 2, -19, 3, 4);
    rect(p.X, 3, -16, 5 + reach, 3);
    rect(p.C, 4, -16, 3 + reach, 2);
    rect(p.shine, 5 + reach, -16, 2, 1);
    rect(p.X, 7 + reach, -18, 4, 4);
    rect(p.s, 8 + reach, -17, 2, 2);
    rect(p.l, 8 + reach, -17, 2, 1);
    return;
  }
  const hand = pose === "walk" ? swing : 0;
  rect(p.X, -4, -20, 5, 5);
  rect(p.c, -3, -19, 3, 4);
  rect(p.X, -4 + Math.sign(hand), -16, 5, 4);
  rect(p.C, -3 + Math.sign(hand), -16, 3, 3);
  rect(p.X, -4 + hand, -13, 5, 4);
  rect(p.s, -3 + hand, -12, 3, 2);
  rect(p.l, -2 + hand, -12, 2, 1);
}

function townLifeHead(ctx, p) {
  const rect = (color, x, y, w, h) => townLifeRect(ctx, color, x, y, w, h);
  townLifeStamp(ctx, townLifeFace, p, -7, -33);
  townLifeStamp(ctx, townLifeHair[p.style], p, -7, -35);
  switch (p.detail) {
    case "glasses":
      rect(p.X, -4, -28, 5, 1);
      rect(p.X, 0, -28, 5, 1);
      rect(p.X, 0, -27, 1, 1);
      rect(p.X, 4, -27, 1, 1);
      rect(p.X, 1, -26, 3, 1);
      rect(p.w, 1, -27, 1, 1);
      break;
    case "earring":
      rect(p.A, -2, -26, 1, 2);
      rect(p.w, -2, -26, 1, 1);
      break;
    case "moustache":
      rect(p.h, 2, -26, 4, 1);
      rect(p.H, 1, -25, 2, 1);
      break;
    case "badge":
      rect("#eac578", 1, -32, 2, 2);
      rect(p.w, 1, -32, 1, 1);
      break;
    case "pencil":
      rect("#dfae68", -3, -29, 1, 3);
      rect(p.w, -3, -29, 1, 1);
      break;
    case "scarf":
      rect(p.A, -4, -23, 6, 2);
      rect(p.a, -4, -21, 2, 4);
      break;
  }
}

function townLifeUmbrella(ctx) {
  const ribs = ["     XXXXXXXX", "   XXOOOFFRRRXX", "  XOOOORFFRRPRRX",
    " XOOOORFFFRRRPPRX", "XOOOORFFFFRRRRPPPX", "XXOOXXXFFXXXRRXXPX",
    "  XX   XX   XX  X"];
  townLifeStamp(ctx, ribs, townLifeObjectColors, -8, -45);
  townLifeRect(ctx, "#414c50", 1, -46, 2, 1);
  townLifeRect(ctx, "#51616a", 8, -39, 1, 21);
  townLifeRect(ctx, "#cbbda1", 8, -18, 2, 1);
}

function townLifePerson(ctx, actor, x, y, facing, step, arm, dark, umbrella) {
  const p = townLifeCast[actor];
  const [near, far, nearLift, farLift] = step < 0 ? [0, 0, 0, 0] : townLifeSteps[step % 8];
  const bob = (step === 2 || step === 6) ? -1 : 0;
  const px = Math.round(x);
  const py = Math.round(y);
  townLifeShadow(ctx, px, py, p.detail === "pack" ? 10 : 8, dark);
  ctx.save();
  ctx.translate(px, py);
  if (facing < 0) ctx.scale(-1, 1);
  townLifeLeg(ctx, p, 2, far, farLift, true);
  townLifeLeg(ctx, p, -3, near, nearLift, false);
  ctx.translate(0, bob);
  if (p.detail === "pack") townLifePack(ctx, p);
  townLifeClothing(ctx, p);
  townLifeHead(ctx, p);
  townLifeArm(ctx, p, umbrella ? "carry" : arm, -Math.sign(near) * Math.min(2, Math.abs(near)));
  if (dark) {
    townLifeRect(ctx, "#c8b690", 3, -20, 2, 1);
    townLifeRect(ctx, "#c5aa88", 5, -27, 1, 1);
  }
  if (umbrella) townLifeUmbrella(ctx);
  ctx.restore();
}

function townLifeCat(ctx, x, y, facing, t, moving, dark) {
  const fur = "#ab7656";
  const shade = "#875f50";
  const ink = "#444e4d";
  const cream = "#e8c69a";
  const frame = moving ? Math.floor(t * 4) % 4 : 0;
  townLifeShadow(ctx, x, y, 6, dark);
  ctx.save();
  ctx.translate(x, y);
  ctx.scale(facing, 1);
  const rect = (color, dx, dy, w, h) => townLifeRect(ctx, color, dx, dy, w, h);
  rect(ink, -5, -6, 10, 4);
  rect(ink, -6, -5, 3, 3);
  rect(fur, -5, -5, 9, 3);
  rect(shade, -4, -6, 6, 2);
  rect(cream, 0, -3, 4, 1);
  rect(ink, -4 + (frame === 1 ? 1 : 0), -2, 2, 2);
  rect(ink, 2 - (frame === 3 ? 1 : 0), -2, 2, 2);
  rect(ink, 1, -10, 1, 3);
  rect(ink, 5, -10, 1, 3);
  rect(ink, 1, -8, 6, 4);
  rect(fur, 2, -8, 4, 3);
  rect(ink, 5, -7, 1, 1);
  rect(cream, 5, -6, 2, 1);
  rect(ink, -8, -7, 2, 4);
  rect(fur, -7, -6, 2, 2);
  rect(shade, -9, -8 - (frame === 2 ? 1 : 0), 2, 3);
  ctx.restore();
}

function townLifeEase(elapsed, start, duration) {
  const t = Math.max(0, Math.min(1, (elapsed - start) / duration));
  return t * t * (3 - 2 * t);
}

function townLifeTransfer(ctx, item, from, to, progress, lift) {
  const x = from[0] + (to[0] - from[0]) * progress;
  const y = from[1] + (to[1] - from[1]) * progress - lift * 4 * progress * (1 - progress);
  townLifeItem(ctx, item, x, y);
}

function townLifePasser(ctx, stage, variant, seconds, reduced, rain, dark) {
  const start = stage.guestRight ? 292 : 166;
  const range = stage.guestRight ? 26 : 35;
  const cycle = ((seconds / 18 + (variant % 13) * 0.069 + 0.12) % 1 + 1) % 1;
  const forward = cycle < 0.5;
  const linear = forward ? cycle * 2 : (1 - cycle) * 2;
  const distance = townLifeEase(linear, 0.08, 0.84);
  const moving = !reduced && linear > 0.08 && linear < 0.92;
  const step = moving ? Math.floor(distance * range / 1.6) % 8 : -1;
  const x = Math.round(start + range * distance);
  const dir = forward ? 1 : -1;
  townLifePerson(ctx, stage.guest, x, 134, dir, step, moving ? "walk" : "rest", dark, rain);
}

const townLifeDefaults = {
  home: "bowl", cafe: "cup", diner: "bowl", market: "produce", shop: "parcel",
  campus: "book", transit: "ticket", park: "seed", workshop: "tool",
};

/**
 * Paint the neighborhood's moving foreground after its scenery.
 * seconds starts at zero for each phase. Reduced motion uses a held end pose.
 */
function drawTownLife(ctx, scene, seconds, reduced) {
  const place = Object.prototype.hasOwnProperty.call(townLifeStages, scene.place) ? scene.place : "market";
  const stage = townLifeStages[place];
  const prop = Object.prototype.hasOwnProperty.call(townLifeThings, scene.prop) ? scene.prop : townLifeDefaults[place];
  const phase = scene.phase || "event";
  const variant = Number.isFinite(scene.variant) ? Math.abs(Math.trunc(scene.variant)) : 0;
  const t = reduced || !Number.isFinite(seconds) ? 0 : Math.max(0, seconds);
  const dark = scene.light === "night" || scene.light === "dusk";
  const rain = scene.weather === "rain";
  const saving = scene.optionId === "save";
  const bought = scene.optionId === "usual" || scene.optionId === "small";
  const receipt = phase === "receipt";
  const hostX = stage.hostX;
  const heroY = 145;
  const hostY = 140;
  const restingX = hostX - 37;
  const receiptProgress = reduced ? 1 : townLifeEase(t, 0.19, 0.83);
  let heroX = restingX;
  let heroFacing = 1;
  let step = -1;
  let arm = "rest";

  if (phase === "intro") {
    const arrival = reduced ? 1 : townLifeEase(t, 0, 1.65);
    heroX = restingX - (1 - arrival) * 30;
    if (arrival < 1) {
      step = Math.floor(arrival * 19) % 8;
      arm = "walk";
    }
  } else if (receipt) {
    const approach = reduced ? 1 : townLifeEase(t, 0, 0.4);
    heroX += approach * (bought ? 10 : 2);
    step = !reduced && approach > 0 && approach < 1 ? Math.floor(approach * 6) : -1;
    arm = receiptProgress > 0.73 || saving ? "carry" : "reach";
  } else if (phase === "evening" || phase === "complete") {
    const leaving = reduced ? 1 : townLifeEase(t, 0.08, 1.7);
    heroX = restingX + 6 - leaving * 23;
    heroFacing = -1;
    if (leaving < 1) step = Math.floor(leaving * 15) % 8;
    arm = bought || saving ? "carry" : step >= 0 ? "walk" : "rest";
  } else if (phase === "insufficient") {
    arm = "carry";
  }

  ctx.save();
  townLifePasser(ctx, stage, variant, t, !!reduced, rain, dark);
  const offering = phase === "intro" || phase === "event" || (receipt && bought && receiptProgress < 0.81);
  townLifePerson(ctx, stage.host, hostX, hostY, -1, -1, offering ? "reach" : "rest", dark, false);
  if (offering && !receipt) townLifeItem(ctx, prop, hostX - 11, hostY - 17);

  if ((place === "home" || place === "park" || place === "workshop") && variant % 3 !== 1) {
    const cycle = reduced ? 0.2 : (t / 14 + 0.13 * (variant % 7)) % 1;
    const linear = cycle < 0.5 ? cycle * 2 : (1 - cycle) * 2;
    const catX = (stage.guestRight ? 179 : 295) + Math.round(townLifeEase(linear, 0.18, 0.83) * 14);
    townLifeCat(ctx, catX, 144, cycle < 0.5 ? 1 : -1, t, !reduced && linear > 0.18 && linear < 0.94, dark);
  }
  heroX = Math.round(heroX);
  townLifePerson(ctx, "player", heroX, heroY, heroFacing, step, arm, dark, false);

  const hand = [heroX + heroFacing * 10, heroY - 17];
  const counter = [hostX - 11, hostY - 17];
  if (receipt && bought) {
    if (!reduced && t < 0.57) {
      const tender = townLifeEase(t, 0.08, 0.38);
      townLifeTransfer(ctx, "coin", [hand[0], hand[1] - 2], [counter[0] + 2, counter[1] + 1], tender, 3);
    }
    townLifeTransfer(ctx, prop, counter, hand, receiptProgress, 4);
    if (scene.optionId === "usual" && receiptProgress > 0.78) {
      townLifeItem(ctx, "bag", heroX - 6, heroY - 8);
    }
  } else if (receipt && saving) {
    const unpack = reduced ? 1 : townLifeEase(t, 0.05, 0.62);
    townLifeTransfer(ctx, stage.free, [heroX - 4, heroY - 12], hand, unpack, 2);
  } else if ((phase === "evening" || phase === "complete") && (bought || saving)) {
    townLifeItem(ctx, saving ? stage.free : prop, hand[0], hand[1], heroFacing < 0);
    if (scene.optionId === "usual") townLifeItem(ctx, "bag", heroX + 6, heroY - 8, true);
  } else if (phase === "insufficient") {
    townLifeItem(ctx, "wallet", hand[0], hand[1]);
  }
  ctx.restore();
}
