const puppeteer = require('puppeteer');
const { links } = require('./arr');

const browserURL = 'http://localhost:9229';

// ===== ВСЕ ВОЗМОЖНЫЕ ID БЛОКОВ =====
const ALL_BLOCK_IDS = [
  'SLOW_AVG_RESPONSE_WITH_EXAMPLES',
  'NO_DICTIONARY_REGIONS',
  'ERRORS_IN_SITEMAPS',
  'MISSING_FAVICON',
  'SITEMAP_NOT_SET',
  'NO_REGIONS',
  'DOCUMENTS_MISSING_DESCRIPTION',
  'DOCUMENTS_MISSING_TITLE',
  'NOT_MOBILE_FRIENDLY',
  'NO_404_ERRORS'
];

// ===== КОНФИГУРАЦИЯ БЛОКОВ =====
const BLOCK_CONFIG = {
  'SLOW_AVG_RESPONSE_WITH_EXAMPLES': {
    name: 'Долгий ответ сервера',
    buttonXPath: '//*[@id="SLOW_AVG_RESPONSE_WITH_EXAMPLES"]/div/div[3]/button/span/span'
  },
  'NO_DICTIONARY_REGIONS': {
    name: 'Добавьте сайт в Яндекс Бизнес',
    buttonXPath: null // <-- ищем по классу DiagnosisChecklistProblemCheckButton-SubmitButton
  },
  'ERRORS_IN_SITEMAPS': {
    name: 'Ошибки Sitemap',
    buttonXPath: null
  },
  'MISSING_FAVICON': {
    name: 'Файл favicon не найден',
    buttonXPath: null
  },
  'SITEMAP_NOT_SET': {
    name: 'Нет используемых роботом файлов Sitemap',
    buttonXPath: '//*[@id="SITEMAP_NOT_SET"]/div/div[2]/div/div/div/div/div/div[2]/button/span/span'
  },
  'NO_REGIONS': {
    name: 'Укажите регион вашего сайта',
    buttonXPath: '//*[@id="NO_REGIONS"]/div/div[2]/div/div/div/div/div/div[2]/button/span/span'
  },
  'DOCUMENTS_MISSING_DESCRIPTION': {
    name: 'Отсутствуют метатеги <Description>',
    buttonXPath: '//*[@id="DOCUMENTS_MISSING_DESCRIPTION"]/div/div[2]/div/div/div/div/div/div[2]/button/span/span'
  },
  'DOCUMENTS_MISSING_TITLE': {
    name: 'Отсутствуют метатеги <title>',
    buttonXPath: '//*[@id="DOCUMENTS_MISSING_TITLE"]/div/div[2]/div/div/div/div/div/div[2]/button/span/span'
  },
  'NOT_MOBILE_FRIENDLY': {
    name: 'Сайт не оптимизирован для мобильных устройств',
    buttonXPath: '//*[@id="NOT_MOBILE_FRIENDLY"]/div/div[2]/div/div/div/div/div/div[2]/button/span/span',
    isMobileFriendly: true
  },
  'NO_404_ERRORS': {
    name: 'Некорректно настроено отображение несуществующих файлов и страниц',
    buttonXPath: '//*[@id="NO_404_ERRORS"]/div/div[2]/div/div/div/div/div/div[2]/button/span/span'
  }
};

// =============================================================================
// БЫСТРЫЕ ФУНКЦИИ
// =============================================================================

// Получение количества рекомендаций
async function getRecommendationsCount(page) {
  try {
    const count = await page.evaluate(() => {
      const titleEl = document.querySelector('.DiagnosisChecklistAccordion-Title');
      if (!titleEl) return null;
      const text = titleEl.textContent || '';
      const match = text.match(/Рекомендации\s*•\s*(\d+)/);
      return match ? parseInt(match[1]) : null;
    });
    return count;
  } catch {
    return null;
  }
}

// Быстрое получение ID всех блоков на странице
async function getBlockIdsOnPage(page) {
  try {
    const ids = await page.evaluate(() => {
      const container = document.querySelector('.DiagnosisChecklistAccordion-Content');
      if (!container) return [];
      const blocks = container.querySelectorAll('div[id]');
      return Array.from(blocks).map(block => block.id);
    });
    return ids;
  } catch {
    return [];
  }
}

// Быстрое нажатие кнопки в блоке
async function pressButtonInBlock(page, blockId, buttonXPath) {
  try {
    // Открываем блок
    await page.evaluate((id) => {
      const block = document.getElementById(id);
      if (!block) return;
      const header = block.querySelector('.Accordion-Header');
      if (header) header.click();
    }, blockId);

    // Увеличено с 400 до 800мс — чтобы кнопка успела отрисоваться
    await new Promise(resolve => setTimeout(resolve, 400));

    let pressed = false;

    // 1) Пытаемся по XPath (если задан)
    if (buttonXPath) {
      pressed = await page.evaluate((xpath) => {
        try {
          const result = document.evaluate(xpath, document, null, XPathResult.FIRST_ORDERED_NODE_TYPE, null);
          const el = result.singleNodeValue;
          if (el) {
            const btn = el.closest('button');
            if (btn && !btn.disabled) { btn.click(); return true; }
          }
        } catch {}
        return false;
      }, buttonXPath);
    }

    // 2) Fallback — ищем по классу внутри блока (универсально для всех DiagnosisChecklistProblem)
    if (!pressed) {
      pressed = await page.evaluate((id) => {
        const block = document.getElementById(id);
        if (!block) return false;

        // Основной селектор кнопки "Проверить"
        const btn = block.querySelector('button.DiagnosisChecklistProblemCheckButton-SubmitButton');
        if (btn && !btn.disabled && btn.offsetParent !== null) {
          btn.click();
          return true;
        }

        // Запасной вариант — любая кнопка с текстом "Проверить"
        const buttons = block.querySelectorAll('button');
        for (const b of buttons) {
          if (!b.disabled && b.offsetParent !== null && b.textContent.includes('Проверить')) {
            b.click();
            return true;
          }
        }
        return false;
      }, blockId);
    }

    return pressed;
  } catch {
    return false;
  }
}

// =============================================================================
// ОСНОВНАЯ ФУНКЦИЯ
// =============================================================================

(async () => {
  let browser;

  const results = [];
  const mobileFriendlyDomains = [];
  const errorDomains = [];
  const noRecommendationsDomains = [];
  const no404ErrorsDomains = [];
  const noDictionaryRegionsDomains = []; // <-- НОВЫЙ МАССИВ

  console.log('='.repeat(70));
  console.log('🚀 БЫСТРАЯ ПРОВЕРКА РЕКОМЕНДАЦИЙ');
  console.log('='.repeat(70));
  console.log(`📊 Всего доменов: ${links.length}\n`);

  try {
    browser = await puppeteer.connect({
      browserURL: browserURL,
      defaultViewport: null
    });

    for (let i = 0; i < links.length; i++) {
      const domain = links[i].trim();
      const url = `https://webmaster.yandex.ru/site/https:${domain}:443/optimization/checklist/`;

      console.log(`[${i+1}/${links.length}] ${domain}`);

      let page;
      try {
        page = await browser.newPage();
        await page.setViewport({ width: 1900, height: 1000 });

        await page.goto(url, {
          waitUntil: 'domcontentloaded',
          timeout: 20000
        });

        await new Promise(resolve => setTimeout(resolve, 400));

        const totalRecs = await getRecommendationsCount(page);

        if (totalRecs === null || totalRecs === 0) {
          console.log(`   📌 Рекомендаций нет (0)`);
          noRecommendationsDomains.push(domain);
          continue;
        }

        console.log(`   📊 Рекомендаций: ${totalRecs}`);

        const blockIds = await getBlockIdsOnPage(page);
        const blocksToCheck = blockIds.filter(id => ALL_BLOCK_IDS.includes(id));

        console.log(`   🎯 Блоков для проверки: ${blocksToCheck.length}`);

        // NOT_MOBILE_FRIENDLY
        if (blockIds.includes('NOT_MOBILE_FRIENDLY')) {
          mobileFriendlyDomains.push(domain);
          console.log(`   📱 Есть "Сайт не оптимизирован для мобильных"`);
        }

        // NO_404_ERRORS
        if (blockIds.includes('NO_404_ERRORS')) {
          no404ErrorsDomains.push(domain);
          console.log(`   🔍 Есть "Некорректно настроено отображение несуществующих файлов"`);
        }

        // NO_DICTIONARY_REGIONS (НОВОЕ)
        if (blockIds.includes('NO_DICTIONARY_REGIONS')) {
          noDictionaryRegionsDomains.push(domain);
          console.log(`   🏢 Есть "Добавьте сайт в Яндекс Бизнес"`);
        }

        // Нажимаем кнопки
        let pressedCount = 0;
        const pressedBlocks = [];
        const failedBlocks = [];

        for (const blockId of blocksToCheck) {
          const config = BLOCK_CONFIG[blockId];
          const buttonXPath = config ? config.buttonXPath : null;

          const pressed = await pressButtonInBlock(page, blockId, buttonXPath);

          if (pressed) {
            pressedCount++;
            pressedBlocks.push(blockId);
          } else {
            failedBlocks.push(blockId);
          }

          await new Promise(resolve => setTimeout(resolve, 300));
        }

        const isComplete = (pressedCount === totalRecs);

        results.push({
          domain,
          total: totalRecs,
          pressed: pressedCount,
          complete: isComplete,
          pressedBlocks,
          failedBlocks,
          hasMobileIssue: blockIds.includes('NOT_MOBILE_FRIENDLY'),
          hasNo404Issue: blockIds.includes('NO_404_ERRORS'),
          hasNoDictionaryRegions: blockIds.includes('NO_DICTIONARY_REGIONS')
        });

        if (isComplete) {
          console.log(`   ✅ ВСЕ ${pressedCount} обработаны`);
        } else {
          console.log(`   ⚠️ ${pressedCount} из ${totalRecs}`);
        }

      } catch (error) {
        console.log(`   ❌ Ошибка: ${error.message}`);
        errorDomains.push({ domain, error: error.message });
      } finally {
        if (page && !page.isClosed()) {
          await page.close().catch(() => {});
        }
      }

      await new Promise(resolve => setTimeout(resolve, 500));
    }

    await browser.disconnect();

    // ===== ОТЧЕТ =====
    console.log('\n' + '='.repeat(70));
    console.log('📊 ИТОГОВЫЙ ОТЧЕТ');
    console.log('='.repeat(70));

    const total = results.length;
    const complete = results.filter(r => r.complete).length;
    const partial = results.filter(r => !r.complete && r.pressed > 0).length;
    const empty = noRecommendationsDomains.length;
    const errors = errorDomains.length;

    console.log(`\n📈 СТАТИСТИКА:`);
    console.log(`✅ Полностью обработано: ${complete}`);
    console.log(`⚠️ Частично обработано: ${partial}`);
    console.log(`📌 Без рекомендаций: ${empty}`);
    console.log(`❌ Ошибок: ${errors}`);
    console.log(`📋 Всего: ${links.length}`);

    // Частично обработанные
    const partialResults = results.filter(r => !r.complete && r.pressed > 0);
    if (partialResults.length > 0) {
      console.log(`\n⚠️ ЧАСТИЧНО ОБРАБОТАННЫЕ:`);
      partialResults.forEach((r, idx) => {
        console.log(`   ${idx+1}. ${r.domain} — ${r.pressed}/${r.total}`);
      });
    }

    // NOT_MOBILE_FRIENDLY
    if (mobileFriendlyDomains.length > 0) {
      console.log(`\n📱 "САЙТ НЕ ОПТИМИЗИРОВАН ДЛЯ МОБИЛЬНЫХ":`);
      mobileFriendlyDomains.forEach((d, idx) => {
        const r = results.find(res => res.domain === d);
        console.log(`   ${idx+1}. ${d} ${r ? `(рекомендаций: ${r.total})` : ''}`);
      });
      console.log(`   📊 Всего: ${mobileFriendlyDomains.length}`);
    }

    // NO_404_ERRORS
    if (no404ErrorsDomains.length > 0) {
      console.log(`\n🔍 "НЕКОРРЕКТНО НАСТРОЕНО ОТОБРАЖЕНИЕ НЕСУЩЕСТВУЮЩИХ ФАЙЛОВ":`);
      no404ErrorsDomains.forEach((d, idx) => {
        const r = results.find(res => res.domain === d);
        console.log(`   ${idx+1}. ${d} ${r ? `(рекомендаций: ${r.total})` : ''}`);
      });
      console.log(`   📊 Всего: ${no404ErrorsDomains.length}`);
    }

    // NO_DICTIONARY_REGIONS (НОВЫЙ ОТЧЁТ)
    if (noDictionaryRegionsDomains.length > 0) {
      console.log(`\n🏢 "ДОБАВЬТЕ САЙТ В ЯНДЕКС БИЗНЕС":`);
      noDictionaryRegionsDomains.forEach((d, idx) => {
        const r = results.find(res => res.domain === d);
        console.log(`   ${idx+1}. ${d} ${r ? `(рекомендаций: ${r.total})` : ''}`);
      });
      console.log(`   📊 Всего: ${noDictionaryRegionsDomains.length}`);
    }

    console.log('\n' + '='.repeat(70));
    console.log('🏁 ГОТОВО!');
    console.log('='.repeat(70));

  } catch (error) {
    console.error('\n🔥 Критическая ошибка:', error.message);
    if (browser) await browser.disconnect().catch(() => {});
  }
})();