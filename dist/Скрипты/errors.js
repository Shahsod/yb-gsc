const puppeteer = require('puppeteer');
const { links } = require('./arr');

const browserURL = 'http://localhost:9229';

const ERROR_BLOCKS_TO_CHECK = [
  {
    id: 'SLOW_AVG_RESPONSE_WITH_EXAMPLES',
    name: 'Долгий ответ сервера',
    headerText: 'Долгий ответ сервера',
    buttonXPath: '//*[@id="SLOW_AVG_RESPONSE_WITH_EXAMPLES"]/div/div[3]/button/span/span',
  },
  {
    id: 'DNS_ERROR',
    name: 'Ошибка DNS',
    headerText: 'Не удалось подключиться к серверу из-за ошибки DNS',
    buttonXPath: '//*[@id="DNS_ERROR"]/div/div[2]/button/span/span',
  },
  {
    id: 'URL_ALERT_4XX',
    name: 'Страницы с HTTP-кодом 4xx',
    headerText: 'Некоторые страницы сайта отвечают HTTP-кодом 4xx',
    buttonXPath: null
  },
  {
    id: 'CONNECT_FAILED',
    name: 'Ошибка подключения к серверу',
    headerText: 'Не удалось подключиться из-за ошибки сервера',
    buttonXPath: '//*[@id="CONNECT_FAILED"]/div/div[2]/button/span/span'
  },
];

// =============================================================================
// БЫСТРЫЕ ФУНКЦИИ
// =============================================================================

// Быстрое получение ID всех блоков ошибок на странице
async function getErrorBlockIds(page) {
  try {
    const ids = await page.evaluate(() => {
      const container = document.querySelector('.DiagnosisChecklistErrors-ErrorsContainer');
      if (!container) return [];
      const blocks = container.querySelectorAll('div[id]');
      return Array.from(blocks).map(block => block.id);
    });
    return ids;
  } catch {
    return [];
  }
}

// Быстрая проверка наличия блока
async function blockExists(page, blockId) {
  try {
    const exists = await page.evaluate((id) => {
      return document.getElementById(id) !== null;
    }, blockId);
    return exists;
  } catch {
    return false;
  }
}

// Быстрое нажатие кнопки в блоке
async function pressButtonInBlock(page, blockId, buttonXPath) {
  try {
    let pressed = false;
    
    // Пробуем по XPath
    if (buttonXPath) {
      pressed = await page.evaluate((xpath) => {
        const result = document.evaluate(xpath, document, null, XPathResult.FIRST_ORDERED_NODE_TYPE, null);
        const el = result.singleNodeValue;
        if (el) {
          const btn = el.closest('button');
          if (btn) {
            btn.click();
            return true;
          }
        }
        return false;
      }, buttonXPath);
    }
    
    // Если не нажали, ищем по классу внутри блока
    if (!pressed) {
      pressed = await page.evaluate((id) => {
        const block = document.getElementById(id);
        if (!block) return false;
        
        const btn = block.querySelector('button.DiagnosisChecklistProblemCheckButton-SubmitButton');
        if (btn) {
          btn.click();
          return true;
        }
        
        const buttons = block.querySelectorAll('button');
        for (const b of buttons) {
          if (b.textContent.includes('Проверить')) {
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

// Проверка, запущена ли уже проверка
async function isCheckingInProgress(page, blockId) {
  try {
    const result = await page.evaluate((id) => {
      const block = document.getElementById(id);
      if (!block) return false;
      const statusElement = block.querySelector('.DiagnosisChecklistProblemTitle-Status');
      return statusElement && statusElement.textContent.includes('Проверяем');
    }, blockId);
    return result;
  } catch {
    return false;
  }
}

// =============================================================================
// ОСНОВНАЯ ФУНКЦИЯ
// =============================================================================

(async () => {
  let browser;
  
  // Статистика по блокам
  const blockStats = {};
  ERROR_BLOCKS_TO_CHECK.forEach(block => {
    blockStats[block.id] = {
      name: block.name,
      found: 0,
      pressed: 0,
      alreadyPressed: 0,
      notFound: 0,
      domains: []
    };
  });
  
  // Общие массивы
  const allResults = [];
  const errorDomains = [];
  const domainsWithoutBlocks = [];
  const newBlockIds = new Set();

  console.log('='.repeat(70));
  console.log('🚀 БЫСТРАЯ ПРОВЕРКА БЛОКОВ ОШИБОК');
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

        // БЫСТРЫЙ переход
        await page.goto(url, {
          waitUntil: 'domcontentloaded',
          timeout: 20000
        });

        await new Promise(resolve => setTimeout(resolve, 800));

        // Получаем ID всех блоков ошибок
        const blockIds = await getErrorBlockIds(page);
        
        if (blockIds.length === 0) {
          console.log(`   📌 Нет блоков ошибок`);
          domainsWithoutBlocks.push(domain);
          continue;
        }

        console.log(`   📊 Блоков ошибок: ${blockIds.length}`);

        // Проверяем каждый блок из конфигурации
        const foundBlocks = [];
        const pressedBlocks = [];
        const domainErrors = [];
        
        for (const block of ERROR_BLOCKS_TO_CHECK) {
          const blockId = block.id;
          
          // Проверяем наличие блока
          const exists = blockIds.includes(blockId) && await blockExists(page, blockId);
          
          if (!exists) {
            continue;
          }
          
          console.log(`   🔍 ${block.name}`);
          foundBlocks.push(blockId);
          domainErrors.push(block.name);
          
          // Обновляем статистику
          blockStats[blockId].found++;
          blockStats[blockId].domains.push(domain);
          
          // Проверяем, есть ли кнопка
          if (block.buttonXPath) {
            // Проверяем, не запущена ли уже проверка
            const isChecking = await isCheckingInProgress(page, blockId);
            
            if (isChecking) {
              console.log(`      ✅ Проверка уже запущена`);
              blockStats[blockId].alreadyPressed++;
              pressedBlocks.push(blockId);
            } else {
              // Пробуем нажать кнопку
              const pressed = await pressButtonInBlock(page, blockId, block.buttonXPath);
              
              if (pressed) {
                console.log(`      ✅ Кнопка нажата!`);
                blockStats[blockId].pressed++;
                pressedBlocks.push(blockId);
              } else {
                console.log(`      ⚠️ Не удалось нажать кнопку`);
                blockStats[blockId].notFound++;
              }
            }
          } else {
            // Блок без кнопки
            console.log(`      📝 Блок без кнопки`);
            pressedBlocks.push(blockId);
          }
          
          await new Promise(resolve => setTimeout(resolve, 300));
        }

        // Проверяем новые блоки (которых нет в конфигурации)
        const knownIds = ERROR_BLOCKS_TO_CHECK.map(b => b.id);
        const unknownIds = blockIds.filter(id => !knownIds.includes(id));
        if (unknownIds.length > 0) {
          unknownIds.forEach(id => newBlockIds.add(id));
          console.log(`   🆕 Новые блоки: ${unknownIds.join(', ')}`);
        }

        // Сохраняем результат
        allResults.push({
          domain,
          foundBlocks,
          pressedBlocks,
          unknownBlocks: unknownIds,
          errors: domainErrors
        });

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

    // ===== ИТОГОВЫЙ ОТЧЕТ =====
    console.log('\n' + '='.repeat(70));
    console.log('📊 ИТОГОВЫЙ ОТЧЕТ ПО ОШИБКАМ');
    console.log('='.repeat(70));

    console.log(`\n📈 ОБЩАЯ СТАТИСТИКА:`);
    console.log(`✅ Проверено доменов: ${links.length}`);
    console.log(`📌 Без блоков ошибок: ${domainsWithoutBlocks.length}`);
    console.log(`❌ Ошибок при проверке: ${errorDomains.length}`);

    // ===== ОТЧЕТ ПО КАЖДОМУ БЛОКУ =====
    console.log('\n' + '='.repeat(70));
    console.log('📊 ДЕТАЛЬНАЯ СТАТИСТИКА ПО БЛОКАМ');
    console.log('='.repeat(70));

    // Сначала выводим общую статистику по блокам
    console.log('\n📈 СТАТИСТИКА ПО БЛОКАМ:');
    console.log('   Блок | Найдено | Нажато | Уже запущено | Не нажато');
    console.log('   ' + '-'.repeat(60));
    
    for (const [id, stat] of Object.entries(blockStats)) {
      if (stat.found === 0) continue;
      console.log(`   ${stat.name.padEnd(30)} | ${String(stat.found).padEnd(7)} | ${String(stat.pressed).padEnd(6)} | ${String(stat.alreadyPressed).padEnd(13)} | ${String(stat.notFound).padEnd(9)}`);
    }

    // ===== СПИСОК ДОМЕНОВ ПО КАЖДОМУ БЛОКУ =====
    console.log('\n' + '='.repeat(70));
    console.log('📋 СПИСОК ДОМЕНОВ ПО ТИПАМ ОШИБОК');
    console.log('='.repeat(70));

    for (const [id, stat] of Object.entries(blockStats)) {
      if (stat.found === 0) continue;
      
      console.log(`\n🔍 ${stat.name} (${stat.found} доменов):`);
      
      // Получаем домены для этого блока
      const domainsWithBlock = allResults
        .filter(r => r.foundBlocks.includes(id))
        .map(r => r.domain);
      
      // Показываем первые 10, остальные сокращаем
      const showCount = Math.min(domainsWithBlock.length, 10);
      for (let i = 0; i < showCount; i++) {
        const status = allResults.find(r => r.domain === domainsWithBlock[i]);
        const pressed = status?.pressedBlocks.includes(id) ? '✅' : '⚠️';
        console.log(`   ${pressed} ${domainsWithBlock[i]}`);
      }
      if (domainsWithBlock.length > 10) {
        console.log(`   ... и еще ${domainsWithBlock.length - 10} доменов`);
      }
    }

    // ===== ОТДЕЛЬНЫЙ ОТЧЕТ: ДОЛГИЙ ОТВЕТ СЕРВЕРА =====
    console.log('\n' + '='.repeat(70));
    console.log('⏱️  ОТЧЕТ ПО БЛОКУ "ДОЛГИЙ ОТВЕТ СЕРВЕРА"');
    console.log('='.repeat(70));

    const slowResponseDomains = allResults
      .filter(r => r.foundBlocks.includes('SLOW_AVG_RESPONSE_WITH_EXAMPLES'))
      .map(r => r.domain);

    if (slowResponseDomains.length > 0) {
      console.log(`\n📊 Найдено на ${slowResponseDomains.length} доменах:`);
      slowResponseDomains.forEach((domain, idx) => {
        const result = allResults.find(r => r.domain === domain);
        const status = result?.pressedBlocks.includes('SLOW_AVG_RESPONSE_WITH_EXAMPLES') ? '✅ нажата' : '⚠️ не нажата';
        console.log(`   ${idx+1}. ${domain} — ${status}`);
      });
      console.log(`\n📋 Всего: ${slowResponseDomains.length}`);
    } else {
      console.log(`\n✅ Не найдено ни одного домена с этой ошибкой`);
    }

    // ===== СПИСОК НОВЫХ БЛОКОВ =====
    if (newBlockIds.size > 0) {
      console.log('\n' + '='.repeat(70));
      console.log('🆕 НОВЫЕ БЛОКИ (не в конфигурации)');
      console.log('='.repeat(70));
      console.log(`\n📊 Уникальных новых блоков: ${newBlockIds.size}`);
      const sortedIds = Array.from(newBlockIds).sort();
      sortedIds.forEach((id, idx) => {
        console.log(`   ${idx+1}. ${id}`);
      });
    }

    // ===== КОМПАКТНЫЙ СПИСОК ДЛЯ КОПИРОВАНИЯ =====
    console.log('\n' + '='.repeat(70));
    console.log('📝 КОМПАКТНЫЙ СПИСОК ДЛЯ КОПИРОВАНИЯ');
    console.log('='.repeat(70));
    
    // Список доменов с "Долгий ответ сервера"
    if (slowResponseDomains.length > 0) {
      console.log('\n⏱️ ДОЛГИЙ ОТВЕТ СЕРВЕРА:');
      slowResponseDomains.forEach(d => console.log(`   ${d}`));
    }

    console.log('\n' + '='.repeat(70));
    console.log('🏁 ГОТОВО!');
    console.log('='.repeat(70));

  } catch (error) {
    console.error('\n🔥 Критическая ошибка:', error.message);
    if (browser) await browser.disconnect().catch(() => {});
  }
})();