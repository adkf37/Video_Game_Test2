// Drive the real web export with synthetic orientation readings. No physical sensors in CI.
import {chromium} from 'playwright';
import assert from 'node:assert/strict';
const browser = await chromium.launch({channel:'chrome', args:['--enable-unsafe-swiftshader']});
try {
  const page = await browser.newPage({viewport:{width:844,height:390}, isMobile:true, hasTouch:true});
  page.setDefaultTimeout(60000);
  const errors = [];
  page.on('pageerror', e => errors.push(String(e)));
  page.on('console', m => { if (m.type()==='error') console.log(m.text().slice(0,250)); });
  await page.addInitScript(() => {
    Object.defineProperty(screen.orientation, 'angle', {value:90});
    window.requests = 0;
    window.DeviceOrientationEvent.requestPermission = async () => {
      window.requests++;
      return window.requests === 1 ? 'granted' : 'denied';
    };
    window.roll = beta => dispatchEvent(Object.assign(new Event('deviceorientation'), {beta,gamma:-60}));
  });
  await page.goto((process.env.GAME_TEST_URL || 'http://127.0.0.1:8080') + '/mobile');
  await page.selectOption('#course','4');
  await page.click('#launch');
  await page.evaluate(() => window.roll(5));
  await page.waitForSelector('#ready');
  assert.equal(await page.getAttribute('#play','data-course'),'4');
  await page.click('#start');
  await page.waitForSelector('#play[data-race-state="2"]');
  await page.waitForFunction(() => Number(document.querySelector('#speed').textContent)>5);
  const steering = direction => page.waitForFunction(d => {
    const input = Number(document.querySelector('#play').dataset.steer);
    return d === 0 ? input === 0 : input * d > .85;
  }, direction, {timeout:10000});
  await page.evaluate(() => window.roll(31));
  await steering(1);
  await page.click('#tilt-indicator');
  await steering(0);
  await page.evaluate(() => window.roll(4));
  await steering(-1);
  await page.click('#pause');
  await page.click('#switch-steering'); // manual thumb mode
  await page.click('#switch-steering'); // permission denied on retry
  await page.waitForFunction(() => document.querySelector('#steering-note').textContent.includes('unavailable'));
  await page.click('#resume');
  await page.waitForSelector('#play[data-race-state="2"]');
  const rect = await page.locator('#wheel').boundingBox();
  await page.mouse.move(rect.x+rect.width-4, rect.y+rect.height/2);
  await page.mouse.down();
  await steering(1);
  await page.mouse.up();
  await steering(0);
  assert.deepEqual(errors, []);
  console.log('TILT PASS: Andes Pass, acceleration, both turns, recenter, denied permission, thumb steering and release.');
} finally {
  await browser.close();
}
