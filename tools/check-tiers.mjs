// Checks the examples of docs/difficulty.html against the real solver:
// every mark an example claims must be found at the tier's level, and not at
// the level below. Usage: node tools/check-tiers.mjs   (exit code 1 on problems)
import { EXAMPLES, TIERS, analyse } from '../docs/tiers.js';

let failures = 0;
for (const example of EXAMPLES) {
  const { problems } = analyse(example);
  const tier = TIERS[example.tier - 1];
  const label = `tier ${tier.n} (level ${tier.level}) - ${example.title}`;
  if (problems.length) {
    failures += 1;
    console.log(`FAIL ${label}`);
    for (const p of problems) console.log(`     ${p}`);
  } else {
    console.log(`ok   ${label}`);
  }
}
console.log(failures ? `${failures} example(s) failed` : `all ${EXAMPLES.length} examples ok`);
process.exit(failures ? 1 : 0);
