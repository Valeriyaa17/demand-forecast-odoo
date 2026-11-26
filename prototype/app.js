const data = window.FORECAST_DATA;
const state = {};
data.products.forEach((product) => {
  state[product.code] = product.shortHistory ? "review" : "draft";
});

let screen = "list";
let selected = data.products[0].code;
let planCode = data.products[0].code;

const screenEl = document.getElementById("screen");
const titleEl = document.getElementById("title");
const crumbEl = document.getElementById("crumb");
const drawer = document.getElementById("drawer");
const msgs = document.getElementById("msgs");

const titles = {
  list: ["Планирование", "Прогнозы спроса"],
  card: ["Прогнозы", "Карточка прогноза"],
  compare: ["Оценка", "Сравнение методов"],
  plan: ["Главный календарный план", "Месячный план"],
  chat: ["Помощник", "Вопросы по прогнозу"],
};

document.querySelectorAll(".nav").forEach((button) => {
  button.addEventListener("click", () => show(button.dataset.screen));
});
document.getElementById("open-chat").addEventListener("click", openChat);
document.getElementById("close-chat").addEventListener("click", () => {
  drawer.hidden = true;
});
document.getElementById("ask").addEventListener("submit", (event) => {
  event.preventDefault();
  const input = document.getElementById("question");
  const text = input.value.trim();
  if (!text) return;
  input.value = "";
  pushMessage("user", text);
  setTimeout(() => pushMessage("bot", reply(text)), 350);
});

const chips = [
  "Какая позиция точнее?",
  "Почему тумба на проверке?",
  "Что учитывает Prophet?",
  "Страховой запас шкафа",
];
const chipsEl = document.getElementById("chips");
chips.forEach((text) => {
  const button = document.createElement("button");
  button.type = "button";
  button.className = "chip";
  button.textContent = text;
  button.addEventListener("click", () => {
    pushMessage("user", text);
    setTimeout(() => pushMessage("bot", reply(text)), 350);
  });
  chipsEl.appendChild(button);
});

function show(next) {
  screen = next;
  document.querySelectorAll(".nav").forEach((button) => {
    button.classList.toggle("active", button.dataset.screen === next);
  });
  const [crumb, title] = titles[next];
  crumbEl.textContent = crumb;
  titleEl.textContent = title;
  if (next === "list") renderList();
  if (next === "card") renderCard();
  if (next === "compare") renderCompare();
  if (next === "plan") renderPlan();
  if (next === "chat") {
    renderChatScreen();
    openChat();
  }
}

function productBy(code) {
  return data.products.find((item) => item.code === code);
}

function badge(code) {
  const value = state[code];
  if (value === "approved") return '<span class="badge ok">Утверждён</span>';
  if (value === "review") return '<span class="badge wait">Требует проверки</span>';
  return '<span class="badge">Черновик</span>';
}

function mapeCell(product) {
  if (product.shortHistory) return "—";
  const value = product.mape.tuned;
  const cls = value > data.limit ? "bad" : "ok";
  return `<span class="badge ${cls}">${value.toFixed(2)}%</span>`;
}

function renderList() {
  const ready = data.products.filter((item) => !item.shortHistory);
  const avg = ready.reduce((sum, item) => sum + item.mape.tuned, 0) / ready.length;
  const review = data.products.filter((item) => state[item.code] === "review").length;
  screenEl.innerHTML = `
    <div class="grid">
      <article class="card"><span class="muted">Позиции MPS</span><b>${data.products.length}</b></article>
      <article class="card"><span class="muted">Средний MAPE Prophet</span><b>${avg.toFixed(2)}%</b></article>
      <article class="card"><span class="muted">Порог проверки</span><b>${data.limit}%</b></article>
      <article class="card"><span class="muted">Ждут решения</span><b>${review}</b></article>
    </div>
    <div class="table-wrap">
      <table>
        <thead><tr><th>Артикул</th><th>Позиция</th><th>Модель</th><th>MAPE</th><th>Статус</th></tr></thead>
        <tbody>
          ${data.products.map((item) => `
            <tr class="clickable" data-code="${item.code}">
              <td>${item.code}</td>
              <td><button class="link" type="button" data-code="${item.code}">${item.name}</button></td>
              <td>${item.shortHistory ? "наивный, история 40 нед." : item.mode}</td>
              <td>${mapeCell(item)}</td>
              <td>${badge(item.code)}</td>
            </tr>`).join("")}
        </tbody>
      </table>
    </div>`;
  screenEl.querySelectorAll("tr.clickable").forEach((row) => {
    row.addEventListener("click", () => {
      selected = row.dataset.code;
      planCode = selected;
      show("card");
    });
  });
}

function chart(product) {
  const points = product.points;
  const values = points.flatMap((point) => [point.y, point.yhat].filter((value) => value != null));
  const min = Math.min(...values) * 0.85;
  const max = Math.max(...values) * 1.08;
  const w = 640;
  const h = 260;
  const pad = 28;
  const x = (index) => pad + (index * (w - pad * 2)) / (points.length - 1);
  const y = (value) => h - pad - ((value - min) / (max - min)) * (h - pad * 2);
  const path = (key) => points.map((point, index) => {
    if (point[key] == null) return "";
    const command = points[index - 1] && points[index - 1][key] != null ? "L" : "M";
    return `${command}${x(index).toFixed(1)},${y(point[key]).toFixed(1)}`;
  }).join(" ");
  const labels = [0, Math.floor(points.length / 2), points.length - 1]
    .map((index) => `<text x="${x(index)}" y="${h - 6}" font-size="11" fill="#6d645b">${points[index].ds.slice(0, 7)}</text>`)
    .join("");
  return `
    <svg class="chart" viewBox="0 0 ${w} ${h}" role="img" aria-label="Факт и прогноз">
      <path d="${path("y")}" fill="none" stroke="#1c1915" stroke-width="2"/>
      <path d="${path("yhat")}" fill="none" stroke="#1f6b4a" stroke-width="2" stroke-dasharray="5 4"/>
      ${labels}
    </svg>
    <div class="legend"><span><i class="swatch" style="background:#1c1915"></i>Факт</span><span><i class="swatch" style="background:#1f6b4a"></i>Prophet</span></div>`;
}

function renderCard() {
  const product = productBy(selected);
  titleEl.textContent = product.name;
  if (product.shortHistory) {
    screenEl.innerHTML = `
      <div class="panel">
        <p>${badge(product.code)} История ${product.weeks} недель короче порога 104.</p>
        <p class="note">Годовая сезонность Prophet на таком ряде не оценивается. Модуль подставляет сезонный наивный прогноз и оставляет запись на проверке. Утвердить её нельзя, пока плановик не примет решение вручную и не появится два полных года продаж.</p>
        <div class="actions">
          <button class="warn" id="back" type="button">К списку</button>
          <button class="ghost" id="why" type="button">Почему так</button>
        </div>
      </div>`;
    document.getElementById("back").addEventListener("click", () => show("list"));
    document.getElementById("why").addEventListener("click", () => {
      openChat();
      pushMessage("user", "Почему тумба на проверке?");
      pushMessage("bot", reply("Почему тумба на проверке?"));
    });
    return;
  }
  const best = Math.min(product.mape.naive, product.mape.hw, product.mape.sarima, product.mape.base, product.mape.tuned);
  const tunedWins = product.mape.tuned === best;
  screenEl.innerHTML = `
    <div class="layout">
      <div class="panel">
        <div class="legend">${badge(product.code)} <span>MAPE ${product.mape.tuned.toFixed(2)}%</span></div>
        ${chart(product)}
      </div>
      <div class="panel">
        <p><b>${product.code}</b><br>${product.name}</p>
        <p>Форма: ${product.mode}. Гибкость тренда ${product.cps}, сезонности ${product.sps}.</p>
        <p>Страховой запас при уровне обслуживания 95% и цикле 4 недели: <b>${product.safety} шт.</b></p>
        <p class="muted">${tunedWins ? "Настроенный Prophet точнее остальных методов на этой позиции." : "На этой позиции другой метод дал меньшую ошибку. Прогноз стоит сверить вручную."}</p>
        <div class="actions">
          <button class="primary" id="run" type="button">Пересчитать</button>
          <button class="primary" id="approve" type="button">Утвердить</button>
          <button class="warn" id="review" type="button">На проверку</button>
          <button class="ghost" id="to-plan" type="button">В месячный план</button>
        </div>
      </div>
    </div>
    <div class="table-wrap" style="margin-top:14px">
      <table>
        <thead><tr><th>Неделя</th><th>Факт</th><th>Прогноз</th><th>Ошибка</th><th>Рабочие дни</th><th>Акция</th></tr></thead>
        <tbody>
          ${product.points.filter((point) => point.yhat != null).map((point) => {
            const ape = Math.abs(point.y - point.yhat) / point.y * 100;
            return `<tr><td>${point.ds}</td><td>${point.y}</td><td>${point.yhat}</td><td>${ape.toFixed(1)}%</td><td>${point.workdays}</td><td>${point.promo ? "да" : "нет"}</td></tr>`;
          }).join("")}
        </tbody>
      </table>
    </div>`;
  document.getElementById("run").addEventListener("click", () => {
    const button = document.getElementById("run");
    button.disabled = true;
    button.textContent = "Считаю…";
    setTimeout(() => {
      button.disabled = false;
      button.textContent = "Пересчитать";
      toast("Прогноз обновлён по сохранённым параметрам Prophet");
    }, 700);
  });
  document.getElementById("approve").addEventListener("click", () => {
    state[product.code] = "approved";
    toast("Прогноз утверждён и может идти в главный план");
    renderCard();
  });
  document.getElementById("review").addEventListener("click", () => {
    state[product.code] = "review";
    toast("Запись отправлена на проверку");
    renderCard();
  });
  document.getElementById("to-plan").addEventListener("click", () => {
    planCode = product.code;
    show("plan");
  });
}

function renderCompare() {
  const rows = data.products.filter((item) => !item.shortHistory);
  const methods = [
    ["naive", "Сезонный наивный"],
    ["hw", "Хольт–Уинтерс"],
    ["sarima", "SARIMA"],
    ["base", "Prophet базовая"],
    ["tuned", "Prophet настроенная"],
  ];
  const avg = (key) => rows.reduce((sum, item) => sum + item.mape[key], 0) / rows.length;
  const max = Math.max(...methods.map(([key]) => avg(key)));
  screenEl.innerHTML = `
    <div class="panel">
      <p>Средний MAPE на 26 неделях тестового периода. Чем короче полоса, тем точнее метод.</p>
      <div class="bars">
        ${methods.map(([key, label]) => {
          const value = avg(key);
          return `<div class="bar-row"><span>${label}</span><div class="track"><div class="fill" style="width:${(value / max) * 100}%;background:${key === "tuned" ? "#1f6b4a" : "#c4a574"}"></div></div><b>${value.toFixed(2)}</b></div>`;
        }).join("")}
      </div>
    </div>
    <div class="table-wrap" style="margin-top:14px">
      <table>
        <thead><tr><th>Артикул</th><th>Наивный</th><th>Хольт–Уинтерс</th><th>SARIMA</th><th>Prophet базовая</th><th>Prophet настроенная</th></tr></thead>
        <tbody>
          ${rows.map((item) => `<tr class="clickable" data-code="${item.code}"><td>${item.code}</td><td>${item.mape.naive.toFixed(2)}</td><td>${item.mape.hw.toFixed(2)}</td><td>${item.mape.sarima.toFixed(2)}</td><td>${item.mape.base.toFixed(2)}</td><td><b>${item.mape.tuned.toFixed(2)}</b></td></tr>`).join("")}
        </tbody>
      </table>
    </div>`;
  screenEl.querySelectorAll("tr.clickable").forEach((row) => {
    row.addEventListener("click", () => {
      selected = row.dataset.code;
      show("card");
    });
  });
}

function renderPlan() {
  const choices = data.products.filter((item) => !item.shortHistory);
  const product = productBy(planCode) || choices[0];
  screenEl.innerHTML = `
    <div class="actions" id="plan-switch">
      ${choices.map((item) => `<button class="${item.code === product.code ? "primary" : "ghost"}" type="button" data-code="${item.code}">${item.code}</button>`).join("")}
    </div>
    <div class="panel">
      <p>Недели суммируются в месяц по четвергу. ${product.name}. Статус прогноза: ${badge(product.code)}</p>
      <table>
        <thead><tr><th>Месяц</th><th>Факт, шт.</th><th>Прогноз, шт.</th><th>Ошибка</th></tr></thead>
        <tbody>
          ${product.monthly.map((item) => `<tr><td>${item.month}</td><td>${item.y}</td><td>${item.yhat}</td><td>${item.ape}%</td></tr>`).join("")}
        </tbody>
      </table>
    </div>`;
  screenEl.querySelectorAll("#plan-switch button").forEach((button) => {
    button.addEventListener("click", () => {
      planCode = button.dataset.code;
      renderPlan();
    });
  });
}

function renderChatScreen() {
  screenEl.innerHTML = `<div class="panel"><p>Помощник открыт справа. Можно спросить про точность, порог 15%, рабочие дни, акции и страховой запас. Ответ строится по таблице расчёта, а не по общему описанию.</p></div>`;
}

function openChat() {
  drawer.hidden = false;
  if (!msgs.childElementCount) {
    pushMessage("bot", "Я смотрю результаты прогноза по пяти позициям и правило для короткой истории. Спросите про точность, проверку или страховой запас.");
  }
}

function pushMessage(role, text) {
  const item = document.createElement("div");
  item.className = `msg ${role}`;
  item.textContent = text;
  msgs.appendChild(item);
  msgs.scrollTop = msgs.scrollHeight;
}

function findProduct(text) {
  const lower = text.toLowerCase();
  return data.products.find((item) => {
    if (lower.includes(item.code.toLowerCase())) return true;
    const nick = (item.name.split("«")[1] || "").replace("»", "").split(/\s+/)[0].toLowerCase();
    return Boolean(nick) && lower.includes(nick);
  });
}

function reply(text) {
  const lower = text.toLowerCase();
  const ready = data.products.filter((item) => !item.shortHistory);
  const named = findProduct(text);
  if (lower.includes("тумб") || lower.includes("провер") || lower.includes("нов")) {
    return "Тумба «Лида» на проверке, потому что история короче 104 недель. Для годовой сезонности Prophet нужны два полных года. Модуль ставит сезонный наивный прогноз и не даёт провести такую запись в план без решения плановика. Порог MAPE 15% — второе такое же правило, для уже длинных рядов.";
  }
  if (lower.includes("страхов")) {
    const product = named && !named.shortHistory ? named : productBy("FURN-001");
    return `${product.name}: разброс ошибки прогноза ${product.sigma} шт. в неделю. При уровне обслуживания 95% и цикле пополнения 4 недели страховой запас ${product.safety} шт. Это z × σ × √L, z = 1,65.`;
  }
  if (lower.includes("учитыв") || lower.includes("регресс") || lower.includes("акци") || lower.includes("рабоч") || lower.includes("prophet")) {
    return "Настроенная модель Prophet берёт недельный спрос, годовую сезонность, число рабочих дней и долю дней акции. Новогодний спад задан отдельным событием. Эти величины известны и на будущее, поэтому в прогноз не попадает ещё не случившийся спрос. Если MAPE кросс-валидации выше 15%, запись уходит на проверку.";
  }
  if (lower.includes("точн") || lower.includes("лучш") || lower.includes("ошиб")) {
    const best = [...ready].sort((a, b) => a.mape.tuned - b.mape.tuned)[0];
    const avg = ready.reduce((sum, item) => sum + item.mape.tuned, 0) / ready.length;
    const lines = ready.map((item) => `${item.code}: ${item.mape.tuned.toFixed(2)}%`).join("\n");
    return `Точнее всего ${best.name}, MAPE ${best.mape.tuned.toFixed(2)}%.\nСреднее по пяти позициям ${avg.toFixed(2)}%.\n${lines}`;
  }
  if (named && !named.shortHistory) {
    return `${named.name}: MAPE настроенного Prophet ${named.mape.tuned.toFixed(2)}% против ${named.mape.base.toFixed(2)}% у базовой модели и ${named.mape.naive.toFixed(2)}% у сезонного наивного. Форма ${named.mode.toLowerCase()}. Статус сейчас: ${state[named.code] === "approved" ? "утверждён" : state[named.code] === "review" ? "на проверке" : "черновик"}.`;
  }
  return "Могу ответить, какая позиция точнее, почему тумба на проверке, что учитывает Prophet и какой страховой запас у шкафа. Нажмите подсказку или напишите артикул.";
}

function toast(text) {
  const item = document.createElement("div");
  item.className = "toast";
  item.textContent = text;
  document.body.appendChild(item);
  setTimeout(() => item.remove(), 2200);
}

show("list");
