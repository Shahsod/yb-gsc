const { links, city, contactPath } = require('./arr');
const puppeteer = require('puppeteer');

(async () => {
  const browserURL = 'http://localhost:9229';
  const browser = await puppeteer.connect({ browserURL });

  const page = await browser.newPage();
  const delay = (ms) => new Promise(resolve => setTimeout(resolve, ms));
  await delay(1000);

  // Массивы для отчета
  const successful = [];
  const errors = [];
  const skipped = []; // регион уже был задан ранее

  console.log('🚀 Запуск скрипта "Добавление региона"');
  console.log(`📊 Всего ссылок для обработки: ${links.length}`);
  console.log(`📁 Путь для контактов: /${contactPath}/`);
  console.log('='.repeat(50));

  /**
   * Умный клик по кнопке с многоуровневым фолбэком.
   * Уровни (от точного к общему), каждый — мгновенный:
   *  1. Точный текст (в контексте, если указан)
   *  2. Частичный текст (XPath contains)
   *  3. Позиционный фолбэк: первая кликабельная кнопка в контексте,
   *     исключая известные "не те" кнопки.
   * Возвращает true при успешном клике, false — если ничего не нашли.
   * НЕ содержит внутренних задержек, чтобы не замедлять цикл из 1000+ итераций.
   */
  async function clickButtonSmart(contextSelector, exactTexts = ['Добавить регион'], partialTexts = ['Добав'], excludeTexts = ['Сохранить', 'Отмена', 'Нет региона']) {
    const context = contextSelector || 'body';

    // Уровень 1: точный текст
    for (const text of exactTexts) {
      const btn = await page.$(`${context} button::-p-text(${text})`);
      if (btn) {
        const ok = await page.evaluate(el => {
          const s = window.getComputedStyle(el);
          return !el.disabled && s.display !== 'none' && s.visibility !== 'hidden';
        }, btn);
        if (ok) { await btn.click(); return true; }
      }
    }

    // Уровень 2: частичное совпадение текста (XPath contains)
    for (const part of partialTexts) {
      // Экранируем одинарные кавычки, если они есть
      const safe = part.replace(/'/g, "\\'");
      const xpath = `//button[contains(., '${safe}')]`;
      const nodes = await page.$x(xpath);
      for (const node of nodes) {
        const ok = await page.evaluate(el => {
          const s = window.getComputedStyle(el);
          return !el.disabled && s.display !== 'none' && s.visibility !== 'hidden';
        }, node);
        if (ok) { await node.click(); return true; }
      }
    }

    // Уровень 3: позиционный фолбэк
    const buttons = await page.$$(`${context} button`);
    for (const btn of buttons) {
      const info = await page.evaluate(el => {
        const s = window.getComputedStyle(el);
        return {
          text: el.innerText.trim(),
          clickable: !el.disabled && s.display !== 'none' && s.visibility !== 'hidden'
        };
      }, btn);
      if (!info.clickable) continue;
      if (excludeTexts.some(x => info.text.includes(x))) continue;
      await btn.click();
      return true;
    }

    return false;
  }

  /**
   * Определяет состояние страницы регионов:
   *  - { status: 'has', regions: [...] } — регион уже задан
   *  - { status: 'empty' }               — региона нет, есть кнопка "Добавить регион"
   *  - { status: 'unknown' }             — не нашли ни регион, ни кнопку за timeout
   * Опрашивает страницу каждые 500 мс, выходит сразу как только что-то найдено.
   */
  async function detectRegionState(timeout = 8000) {
    const start = Date.now();
    while (Date.now() - start < timeout) {
      const state = await page.evaluate(() => {
        const items = Array.from(document.querySelectorAll('ul.RegionsList li.RegionsList-Item'))
          .map(e => e.textContent.trim())
          .filter(t => t && !/не задан/i.test(t));
        const btn = Array.from(document.querySelectorAll('button'))
          .some(b => b.innerText.includes('Добавить регион') && !b.disabled);
        return { items, btn };
      });
      if (state.items.length) return { status: 'has', regions: state.items };
      if (state.btn) return { status: 'empty' };
      await delay(500);
    }
    return { status: 'unknown' };
  }

  for (let i = 0; i < links.length; i++) {
    console.log(`\n🌐 [${i+1}/${links.length}] Обрабатываю: ${links[i]}`);
    console.log(`   Город: ${city[i]}`);

    let errorMessage = '';

    try {
      // Переход на страницу
      const regionsUrl = `https://webmaster.yandex.ru/site/https:${links[i]}:443/serp-snippets/regions/`;
      await page.goto(regionsUrl);
      await delay(1500);

      // ПРОВЕРКА: задан ли регион ранее
      let state = await detectRegionState();

      // Страховка от ложного "региона нет": список мог дорисоваться позже кнопки
      if (state.status === 'empty') {
        await delay(1500);
        state = await detectRegionState(3000);
      }

      // Регион уже есть: перепроверяем после перезагрузки страницы и идем дальше
      if (state.status === 'has') {
        await page.goto(regionsUrl);
        await delay(1500);
        const recheck = await detectRegionState();

        if (recheck.status === 'has') {
          const current = recheck.regions[0];
          const note = current === city[i]
            ? `Регион уже задан: ${current}`
            : `Регион уже задан, но другой: ${current} (ожидался: ${city[i]})`;
          console.log(`   ⏭️ ${note}`);
          skipped.push({ link: links[i], note });
          console.log(`   📊 Прогресс: ${i+1}/${links.length}`);
          continue;
        }
        state = recheck;
      }

      if (state.status === 'unknown') {
        errorMessage = 'Не найден ни регион, ни кнопка (страница не загрузилась или нет авторизации)';
        console.log(`   ❌ ${errorMessage}`);
        errors.push({ link: links[i], error: errorMessage });
        continue;
      }

      console.log('   🔎 Регион не задан, добавляю');

      // ПЕРВАЯ КНОПКА "Добавить регион"
      try {
        const firstClicked = await clickButtonSmart('body');
        if (!firstClicked) {
          throw new Error('Первая кнопка "Добавить регион" не нажалась');
        }
        await delay(1000);
        console.log("   ✅ Первая кнопка 'Добавить регион' нажата");

      } catch (e) {
        errorMessage = 'Региона нет, но кнопка "Добавить регион" не нажалась';
        console.log(`   ❌ ${errorMessage}`);
        errors.push({ link: links[i], error: errorMessage });
        continue;
      }

      // ВТОРАЯ КНОПКА "Добавить регион" (внутри появившегося блока ChangeRegions)
      try {
        await page.waitForSelector('.ChangeRegions', { timeout: 5000 });
        await delay(500);

        const secondClicked = await clickButtonSmart('.ChangeRegions');
        if (!secondClicked) {
          throw new Error('Вторая кнопка "Добавить регион" не найдена');
        }
        await delay(1500);
        console.log("   ✅ Вторая кнопка 'Добавить регион' нажата");

      } catch (e) {
        errorMessage = 'Вторая кнопка "Добавить регион" не найдена';
        console.log(`   ❌ ${errorMessage}`);
        errors.push({ link: links[i], error: errorMessage });
        continue;
      }

      // ВВОД ГОРОДА (поле внутри ChangeRegions, появившееся после нажатия)
      await delay(1500);

      let cityInput = null;
      try {
        const inputsInChangeRegions = await page.$$('.ChangeRegions .g-text-input__control');
        if (inputsInChangeRegions.length > 0) cityInput = inputsInChangeRegions[0];
      } catch (e) {}

      if (!cityInput) {
        const allInputs = await page.$$('.g-text-input__control');
        if (allInputs.length > 0) cityInput = allInputs[0];
      }

      if (!cityInput) {
        errorMessage = 'Не найдено поле для ввода города';
        console.log(`   ❌ ${errorMessage}`);
        errors.push({ link: links[i], error: errorMessage });
        continue;
      }

      await cityInput.click({ clickCount: 3 });
      await cityInput.type(city[i]);
      console.log(`   ✅ Введен город: ${city[i]}`);

      // ВЫБОР ГОРОДА ИЗ СПИСКА
      await delay(1500);
      const selector = '.WmSuggest-Item';
      const elements = await page.$$(selector);
      let citySelected = false;

      if (elements.length > 0) {
        for (const element of elements) {
          const targetWords = city[i].split(' ');
          const text = await page.evaluate(el => el.textContent, element);
          const textWords = text.split(' ');

          const isMatch = targetWords.length === 1 ?
              textWords[0] === targetWords[0] :
              textWords[0] === targetWords[0] && textWords[1] === targetWords[1];

          if (isMatch) {
            await element.click();
            citySelected = true;
            console.log(`   ✅ Выбран город из списка: ${city[i]}`);
            break;
          }
        }
      }

      if (!citySelected) {
        errorMessage = 'Город не найден в списке';
        console.log(`   ❌ ${errorMessage}`);
        errors.push({ link: links[i], error: errorMessage });
        continue;
      }

      // ВВОД ССЫЛКИ
      await delay(1500);
      const contactUrl = `https://${links[i]}/${contactPath}/`;

      let linkInput = null;
      try {
        const urlInputs = await page.$$('.ChangeRegions input[type="url"]');
        if (urlInputs.length > 0) linkInput = urlInputs[0];
      } catch (e) {}

      if (!linkInput) {
        const allInputs = await page.$$('.g-text-input__control');
        if (allInputs.length >= 2) linkInput = allInputs[1];
      }

      if (!linkInput) {
        errorMessage = 'Не найдено поле для ввода ссылки';
        console.log(`   ❌ ${errorMessage}`);
        errors.push({ link: links[i], error: errorMessage });
        continue;
      }

      await linkInput.click({ clickCount: 3 });
      await linkInput.type(contactUrl);
      console.log(`   ✅ Введена ссылка: ${contactUrl}`);

      // СОХРАНЕНИЕ
      await delay(1500);
      const buttonText = 'Сохранить';

      let saved = false;
      const saveButtons = await page.$$('.ChangeRegions button');
      for (const btn of saveButtons) {
        const info = await page.evaluate(el => ({ text: el.innerText.trim(), disabled: el.disabled }), btn);
        if (info.text.includes(buttonText) && !info.disabled) {
          await btn.click();
          saved = true;
          break;
        }
      }

      if (!saved) {
        await page.evaluate((buttonText) => {
          const buttons = Array.from(document.querySelectorAll('button'));
          const targetButton = buttons.find(button => button.innerText.includes(buttonText) && !button.disabled);
          if (targetButton) targetButton.click();
        }, buttonText);
      }

      console.log(`   ✅ Сохранено!`);
      successful.push(links[i]);

      await delay(1000);

    } catch (error) {
      errorMessage = `Ошибка выполнения: ${error.message}`;
      console.log(`   ❌ ${errorMessage}`);
      errors.push({ link: links[i], error: errorMessage });
    }

    console.log(`   📊 Прогресс: ${i+1}/${links.length}`);
  }

  await browser.disconnect();

  // ОТЧЕТ
  console.log('\n' + '='.repeat(60));
  console.log('📊 ДЕТАЛЬНЫЙ ОТЧЕТ');
  console.log('='.repeat(60));

  console.log(`\n📈 СТАТИСТИКА:`);
  console.log(`Всего ссылок: ${links.length}`);
  console.log(`✅ Успешно: ${successful.length}`);
  console.log(`⏭️ Регион уже был задан: ${skipped.length}`);
  console.log(`❌ С ошибками: ${errors.length}`);

  if (errors.length > 0) {
    console.log('\n🚨 ССЫЛКИ С ОШИБКАМИ:');
    console.log('='.repeat(30));
    errors.forEach((err, index) => {
      console.log(`${index + 1}. ${err.link}`);
      console.log(`   Ошибка: ${err.error}`);
    });
  }

  if (skipped.length > 0) {
    console.log('\n⏭️ ПРОПУЩЕНЫ (РЕГИОН УЖЕ БЫЛ):');
    console.log('='.repeat(30));
    skipped.forEach((item, index) => {
      console.log(`${index + 1}. ${item.link}`);
      console.log(`   ${item.note}`);
    });
  }

  if (successful.length > 0) {
    console.log('\n✅ УСПЕШНО ОБРАБОТАННЫЕ:');
    console.log('='.repeat(30));
    successful.forEach((link, index) => {
      console.log(`${index + 1}. ${link}`);
    });
  }

  console.log('\n📁 ИСПОЛЬЗОВАННЫЙ ПУТЬ ДЛЯ ССЫЛОК:');
  console.log(`Формат: https://домен/${contactPath}/`);

  console.log('\n' + '='.repeat(60));
  console.log('🏁 СКРИПТ ЗАВЕРШЕН!');
})();