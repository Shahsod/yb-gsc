const { metricCounterId } = require('./arr');
const puppeteer = require('puppeteer');

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const BTN = {
    bind: 'Привязать к Вебмастеру',
    cancel: 'Отменить',
    repeat: 'Отправить запрос ещё раз',
    unbind: 'Отвязать',
};

// Ключевые слова для fallback-поиска кнопок (если текст переименуют)
const BTN_KEYS = {
    bind: ['привязать'],
    cancel: ['отмен'],
    repeat: ['отправить', 'ещё раз'],
    unbind: ['отвязать'],
};

const norm = (s) => (s || '').toLowerCase().replace(/\s+/g, ' ').trim();

// Текущее состояние элемента с индексом i (все в page, без iframe)
async function getState(page, i) {
    return page.evaluate((i) => {
        const norm = (s) => (s || '').toLowerCase().replace(/\s+/g, ' ').trim();

        const items = document.querySelectorAll('.metr-counter-settings-form__url-card');
        const item = items[i];
        if (!item) return null;

        const input = item.querySelector('input[data-testid^="counter-url-"]');
        const statusEl = item.querySelector('.metr-counter-settings-form__site-webmaster-status-description');

        let statusText = '';
        let statusClass = '';
        if (statusEl) {
            statusText = statusEl.textContent.trim();
            statusClass = statusEl.className || '';
        }

        const buttons = [...item.querySelectorAll('button')].map((b) => {
            const textEl = b.querySelector('.button__text');
            const titleEl = b.querySelector('[title]');
            return {
                text: textEl ? textEl.textContent.trim() : '',
                title: titleEl ? titleEl.getAttribute('title') : '',
                testid: b.getAttribute('data-testid') || '',
            };
        });

        return {
            domain: input ? input.value : 'неизвестно',
            statusText,
            statusClass,
            buttons,
            hasUnbind: buttons.some((b) =>
                norm(b.text) === norm('Отвязать') || norm(b.title) === norm('Отвязать')
            ),
        };
    }, i);
}

// Проверка: есть ли в state кнопка, соответствующая целевому тексту (по тексту/title/ключевым словам)
function hasBtn(s, targetText, keys) {
    if (!s || !s.buttons) return false;
    const t = norm(targetText);
    const kws = (keys || []).map(norm);
    return s.buttons.some((b) => {
        const bt = norm(b.text);
        const bti = norm(b.title);
        if (bt === t || bti === t) return true;
        return kws.length > 0 && kws.every((kw) => bt.includes(kw) || bti.includes(kw));
    });
}

// Подсветка текущего поддомена
async function highlight(page, i, color, scroll = false) {
    return page.evaluate((i, color, scroll) => {
        const items = document.querySelectorAll('.metr-counter-settings-form__url-card');
        const item = items[i];
        if (!item) return;
        if (scroll) item.scrollIntoView({ block: 'center' });
        item.style.outline = `3px solid ${color}`;
        item.style.background = color === '#ffcc00' ? 'rgba(255,204,0,0.12)' : 'transparent';
    }, i, color, scroll);
}

// Клик по кнопке с нужным текстом внутри элемента i (fallback: text → title → keywords)
async function clickBtn(page, i, text, keys) {
    return page.evaluate((i, text, keys) => {
        const norm = (s) => (s || '').toLowerCase().replace(/\s+/g, ' ').trim();

        const items = document.querySelectorAll('.metr-counter-settings-form__url-card');
        const item = items[i];
        if (!item) return false;

        const t = norm(text);
        const kws = (keys || []).map(norm);

        const candidates = [...item.querySelectorAll('button')];

        // 1) точное совпадение по тексту
        let btn = candidates.find((b) => {
            const el = b.querySelector('.button__text');
            return el && norm(el.textContent) === t;
        });
        // 2) по title
        if (!btn) {
            btn = candidates.find((b) => {
                const el = b.querySelector('[title]');
                return el && norm(el.getAttribute('title')) === t;
            });
        }
        // 3) по ключевым словам
        if (!btn && kws.length) {
            btn = candidates.find((b) => {
                const textEl = b.querySelector('.button__text');
                const titleEl = b.querySelector('[title]');
                const bt = norm(textEl ? textEl.textContent : '');
                const bti = norm(titleEl ? titleEl.getAttribute('title') : '');
                return kws.every((kw) => bt.includes(kw) || bti.includes(kw));
            });
        }

        if (!btn) return false;
        btn.scrollIntoView({ block: 'center' });
        btn.click();
        return true;
    }, i, text, keys || []);
}

// Ждем появления кнопки с текстом в элементе i (fallback: text → title → keywords)
async function waitBtn(page, i, text, keys, timeout = 1000) {
    try {
        await page.waitForFunction(
            (i, text, keys) => {
                const norm = (s) => (s || '').toLowerCase().replace(/\s+/g, ' ').trim();

                const items = document.querySelectorAll('.metr-counter-settings-form__url-card');
                const item = items[i];
                if (!item) return false;

                const t = norm(text);
                const kws = (keys || []).map(norm);

                return [...item.querySelectorAll('button')].some((b) => {
                    const textEl = b.querySelector('.button__text');
                    const titleEl = b.querySelector('[title]');
                    const bt = norm(textEl ? textEl.textContent : '');
                    const bti = norm(titleEl ? titleEl.getAttribute('title') : '');
                    if (bt === t || bti === t) return true;
                    return kws.length > 0 && kws.every((kw) => bt.includes(kw) || bti.includes(kw));
                });
            },
            { timeout, polling: 200 },
            i, text, keys || []
        );
        return true;
    } catch {
        return false;
    }
}

// 1 секунда ожидания + перепроверка (всего 2 попытки по 1 сек)
async function waitBtnRetry(page, i, text, keys, tries = 2) {
    for (let t = 0; t < tries; t++) {
        if (await waitBtn(page, i, text, keys, 1000)) return true;
    }
    return false;
}

// Обработка одного поддомена. Возвращает { ok, reason }
async function processItem(page, i) {
    let cancelled = false;
    let repeated = false;
    let bindClicked = false;

    for (let step = 0; step < 8; step++) {
        const s = await getState(page, i);
        if (!s) return { ok: false, reason: 'элемент не найден' };

        // Уже привязан (главный маркер успеха)
        if (s.hasUnbind || hasBtn(s, BTN.unbind, BTN_KEYS.unbind)) {
            return { ok: true };
        }

        // 1) Обычная привязка
        if (hasBtn(s, BTN.bind, BTN_KEYS.bind)) {
            if (bindClicked) return { ok: false, reason: 'после клика кнопка "Привязать" осталась (2 проверки)' };
            await clickBtn(page, i, BTN.bind, BTN_KEYS.bind);
            bindClicked = true;
            await sleep(1000);
            continue;
        }

        // 2) Ждет подтверждения -> Отменить -> Отправить запрос ещё раз
        const waitingConfirm =
            (s.statusText && norm(s.statusText).includes('ждет подтверждения')) ||
            (s.statusText && norm(s.statusText).includes('подтвержд') && !(s.statusClass || '').includes('_success'));
        if (waitingConfirm && hasBtn(s, BTN.cancel, BTN_KEYS.cancel)) {
            if (cancelled) return { ok: false, reason: 'снова "Ждет подтверждения" после повтора' };
            await clickBtn(page, i, BTN.cancel, BTN_KEYS.cancel);
            cancelled = true;
            if (!(await waitBtnRetry(page, i, BTN.repeat, BTN_KEYS.repeat))) {
                return { ok: false, reason: 'искал "Отправить запрос ещё раз" — не нашел (2 проверки)' };
            }
            continue;
        }

        // 3) Не подтвержден -> Отправить запрос ещё раз
        if (hasBtn(s, BTN.repeat, BTN_KEYS.repeat)) {
            if (repeated) return { ok: false, reason: 'после повтора: Не подтвержден в Вебмастере' };
            await clickBtn(page, i, BTN.repeat, BTN_KEYS.repeat);
            repeated = true;
            if (!(await waitBtnRetry(page, i, BTN.unbind, BTN_KEYS.unbind))) {
                return { ok: false, reason: 'после повтора искал "Отвязать" — не нашел (2 проверки), Не подтвержден' };
            }
            continue;
        }

        // 4) Явный error-статус без кнопок действий — пробуем "Отправить запрос ещё раз", если появится
        if (s.statusClass && s.statusClass.includes('_error')) {
            await sleep(1000);
            continue;
        }

        await sleep(1000); // неизвестное состояние, ждем и перепроверяем
    }
    return { ok: false, reason: 'не удалось определить итоговое состояние' };
}

(async () => {
    const browserURL = 'http://localhost:9229';
    const browser = await puppeteer.connect({ browserURL });
    const page = await browser.newPage();
    await page.setViewport({ width: 1920, height: 1080 });

    console.log('🚀 ПРИВЯЗКА ПОДДОМЕНОВ К ЯНДЕКС.МЕТРИКЕ');
    console.log(`🔢 ID счетчика: ${metricCounterId}`);
    console.log('='.repeat(50));

    const successList = [];
    const failedList = [];
    const skippedList = [];

    try {
        const url = `https://metrika.yandex.ru/settings?tab=common&id=${metricCounterId}`;
        console.log('\n🌐 Открываю страницу настроек...');
        await page.goto(url, { waitUntil: 'networkidle2', timeout: 60000 });
        await sleep(5000);

        // Ждём карточки (в новом интерфейсе — .metr-counter-settings-form__url-card, без iframe)
        await page.waitForSelector('.metr-counter-settings-form__url-card', { timeout: 30000 }).catch(() => {});

        // Прокрутка, чтобы подгрузить весь список
        await page.evaluate(async () => {
            await new Promise((resolve) => {
                let total = 0;
                const timer = setInterval(() => {
                    window.scrollBy(0, 300);
                    total += 300;
                    if (total >= document.body.scrollHeight) {
                        clearInterval(timer);
                        resolve();
                    }
                }, 200);
            });
        });
        await page.evaluate(() => window.scrollTo(0, 0));
        await sleep(2000);

        const total = await page.evaluate(
            () => document.querySelectorAll('.metr-counter-settings-form__url-card').length
        );
        console.log(`\n🔍 Найдено поддоменов: ${total}`);

        for (let i = 0; i < total; i++) {
            const before = await getState(page, i);
            const domain = before ? before.domain : 'неизвестно';

            await highlight(page, i, '#ffcc00', true);

            // Уже привязан — пропускаем
            if (before && (before.hasUnbind || hasBtn(before, BTN.unbind, BTN_KEYS.unbind))) {
                await highlight(page, i, '#9aa0a6');
                skippedList.push(domain);
                console.log(`   ⏭️ ${i + 1}/${total} ${domain} — уже привязан`);
                continue;
            }

            try {
                const res = await processItem(page, i);
                await highlight(page, i, res.ok ? '#34a853' : '#ea4335');
                if (res.ok) {
                    successList.push(domain);
                    console.log(`   ✅ ${i + 1}/${total} ${domain} — привязан`);
                } else {
                    failedList.push({ domain, error: res.reason });
                    console.log(`   ❌ ${i + 1}/${total} ${domain} — ${res.reason}`);
                }
            } catch (err) {
                failedList.push({ domain, error: err.message });
                console.log(`   ⚠️ ${i + 1}/${total} ${domain} — ошибка: ${err.message}`);
            }
        }

        console.log('\n' + '='.repeat(60));
        console.log('📊 ФИНАЛЬНЫЙ ОТЧЕТ');
        console.log('='.repeat(60));
        console.log(`\n✅ Привязано: ${successList.length}`);
        successList.forEach((d, i) => console.log(`   ${i + 1}. ${d}`));
        console.log(`\n⏭️ Уже были привязаны: ${skippedList.length}`);
        console.log(`\n❌ Не удалось (${failedList.length}):`);
        if (failedList.length) {
            failedList.forEach((it, i) => console.log(`   ${i + 1}. ${it.domain} — ${it.error}`));
        } else {
            console.log('   Нет');
        }
        console.log('\n🏁 Скрипт завершен!');
    } catch (error) {
        console.log(`\n❌ Критическая ошибка: ${error.message}`);
    }

    await browser.disconnect();
})();