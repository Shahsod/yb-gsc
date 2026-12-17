const { links, turboPages: pages } = require('./arr');
const puppeteer = require('puppeteer');

(async () => {
    const browserURL = 'http://localhost:9229';
    const browser = await puppeteer.connect({ browserURL });

    const page = await browser.newPage();
    await new Promise(resolve => setTimeout(resolve, 500));

    // Массивы для отчета
    const successful = [];
    const failed = [];
    const errors = [];
    const alreadyEnabled = [];

    console.log('🚀 Запуск скрипта "Проверка метрики"');
    console.log(`📊 Всего ссылок для обработки: ${links.length}`);
    console.log('='.repeat(50));

    for (let i = 0; i < links.length; i++) {
        console.log(`\n🌐 [${i+1}/${links.length}] Обрабатываю: ${links[i]}`);

        try {
            await page.goto(`https://webmaster.yandex.ru/site/https:${links[i]}:443/indexing/crawl-metrika/`, {
                waitUntil: 'domcontentloaded',
                timeout: 20000
            });
            await new Promise(resolve => setTimeout(resolve, 1500));

            // Горизонтальный скролл
            await page.evaluate(() => {
                const scrollContainer = document.querySelector('.ScrollableContainer-Wrapper');
                if (scrollContainer) {
                    scrollContainer.scrollLeft = scrollContainer.scrollWidth;
                }
            });
            await new Promise(resolve => setTimeout(resolve, 500));

            // ===== ПРОВЕРЯЕМ СОСТОЯНИЕ ТУМБЛЕРА =====
            const tumblerState = await page.evaluate(() => {
                const switchLabel = document.querySelector('label.g-switch');
                if (!switchLabel) return { found: false };
                
                const hasCheckedClass = switchLabel.classList.contains('g-switch_checked');
                const input = switchLabel.querySelector('input[role="switch"]');
                const hasCheckedAttr = input && input.hasAttribute('checked');
                const stateText = switchLabel.querySelector('.CrawlMetrikaTable-CrawlState');
                const stateTextContent = stateText ? stateText.textContent.trim() : '';
                const isEnabledText = stateTextContent.includes('Включён') || stateTextContent.includes('Включен');
                
                const isEnabled = hasCheckedClass || hasCheckedAttr || isEnabledText;
                
                return {
                    found: true,
                    isEnabled: isEnabled,
                    stateText: stateTextContent
                };
            });

            if (!tumblerState.found) {
                console.log(`   ❌ Тумблер не найден`);
                failed.push(links[i]);
                continue;
            }

            // ===== ЕСЛИ ТУМБЛЕР УЖЕ ВКЛЮЧЕН =====
            if (tumblerState.isEnabled) {
                console.log(`   ⚡ Уже включён (${tumblerState.stateText})`);
                alreadyEnabled.push(links[i]);
                
                // Всё равно нажимаем кнопку Метрики
                await new Promise(resolve => setTimeout(resolve, 500));
                
                const metricButton = await page.evaluate(() => {
                    const buttons = document.querySelectorAll('a, button');
                    for (let btn of buttons) {
                        const text = btn.textContent || '';
                        if (text.includes('Привязать счётчик Метрики') || text.includes('Привязать счетчик Метрики')) {
                            btn.click();
                            return true;
                        }
                    }
                    return false;
                });
                
                if (metricButton) {
                    console.log(`   ✅ Кнопка Метрики нажата`);
                }
                
                await new Promise(resolve => setTimeout(resolve, 800));
                continue;
            }

            // ===== ЕСЛИ ТУМБЛЕР ВЫКЛЮЧЕН - ВКЛЮЧАЕМ =====
            console.log(`   🔄 Включаю тумблер...`);
            
            const clicked = await page.evaluate(() => {
                const switchLabel = document.querySelector('label.g-switch');
                if (switchLabel) {
                    switchLabel.click();
                    return true;
                }
                return false;
            });

            if (!clicked) {
                console.log(`   ❌ Не удалось кликнуть по тумблеру`);
                failed.push(links[i]);
                continue;
            }

            console.log(`   ✅ Тумблер нажат`);
            
            await new Promise(resolve => setTimeout(resolve, 800));
            
            // ===== НАЖИМАЕМ "ПРИВЯЗАТЬ СЧЁТЧИК МЕТРИКИ" =====
            try {
                const metricButton = await page.evaluate(() => {
                    const buttons = document.querySelectorAll('a, button');
                    for (let btn of buttons) {
                        const text = btn.textContent || '';
                        if (text.includes('Привязать счётчик Метрики') || text.includes('Привязать счетчик Метрики')) {
                            btn.click();
                            return true;
                        }
                    }
                    return false;
                });
                
                if (metricButton) {
                    console.log(`   ✅ Кнопка "Привязать счётчик Метрики" нажата`);
                } else {
                    const clickedByXPath = await page.evaluate(() => {
                        const xpath = '//a//span//span[contains(text(), "Привязать счётчик Метрики")]';
                        const result = document.evaluate(xpath, document, null, XPathResult.FIRST_ORDERED_NODE_TYPE, null);
                        const span = result.singleNodeValue;
                        if (span) {
                            const link = span.closest('a');
                            if (link) {
                                link.click();
                                return true;
                            }
                        }
                        return false;
                    });
                    
                    if (clickedByXPath) {
                        console.log(`   ✅ Кнопка "Привязать счётчик Метрики" нажата (по XPath)`);
                    } else {
                        console.log(`   ⚠️  Кнопка "Привязать счётчик Метрики" не найдена`);
                    }
                }
            } catch (metricError) {
                console.log(`   ⚠️  Ошибка при нажатии кнопки Метрики: ${metricError.message}`);
            }
            
            await new Promise(resolve => setTimeout(resolve, 1000));
            
            successful.push(links[i]);
            
        } catch (error) {
            console.log(`   ⚠️  Ошибка: ${error.message}`);
            errors.push({ link: links[i], error: error.message });
        }

        console.log(`   📊 Прогресс: ${i+1}/${links.length}`);
    }

    // ОТЧЕТ
    console.log('\n' + '='.repeat(60));
    console.log('📊 ДЕТАЛЬНЫЙ ОТЧЕТ');
    console.log('='.repeat(60));

    console.log(`\n📈 СТАТИСТИКА:`);
    console.log(`Всего ссылок: ${links.length}`);
    console.log(`✅ Включено сейчас: ${successful.length}`);
    console.log(`⚡ Уже было включено: ${alreadyEnabled.length}`);
    console.log(`❌ Не найдена кнопка: ${failed.length}`);
    console.log(`⚠️  Ошибок выполнения: ${errors.length}`);

    if (errors.length > 0) {
        console.log('\n🔴 ССЫЛКИ С ОШИБКАМИ:');
        console.log('='.repeat(50));
        errors.forEach((err, index) => {
            console.log(`${index + 1}. ${err.link} — ${err.error}`);
        });
    }

    if (failed.length > 0) {
        console.log('\n🚨 ССЫЛКИ ГДЕ НЕ НАЙДЕН ТУМБЛЕР:');
        console.log('='.repeat(50));
        failed.forEach((link, index) => {
            console.log(`${index + 1}. ${link}`);
        });
    }

    if (alreadyEnabled.length > 0) {
        console.log('\n⚡ ССЫЛКИ ГДЕ ТУМБЛЕР УЖЕ БЫЛ ВКЛЮЧЕН:');
        console.log('='.repeat(50));
        alreadyEnabled.forEach((link, index) => {
            console.log(`${index + 1}. ${link}`);
        });
    }

    if (successful.length > 0) {
        console.log('\n✅ УСПЕШНО ВКЛЮЧЕНЫ:');
        console.log('='.repeat(50));
        successful.forEach((link, index) => {
            console.log(`${index + 1}. ${link}`);
        });
    }

    console.log('\n' + '='.repeat(60));
    console.log('🏁 СКРИПТ ЗАВЕРШЕН!');
    console.log('='.repeat(60));
})();