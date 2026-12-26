# CHANGELOG

## v0.3.0 (2026-12-26)

### Bug Fixes

- Atomically persist INI updates and isolate file addresses
  ([`a41073c`](https://github.com/umanamente/py-configmodel/commit/a41073c83f894e777345faa79038e6d0fd0922b5))

- Bind nested sections per root and discover inherited model fields safely
  ([`cf7791a`](https://github.com/umanamente/py-configmodel/commit/cf7791a49a16112b2cb1610716100b4e06a1d1e0))

- Coordinate delayed commits with the serializer lock
  ([`2b3d3d4`](https://github.com/umanamente/py-configmodel/commit/2b3d3d46297fa73749912a787cbbce52ac452d5a))

- Make delayed writes repeatable and flush pending changes on close
  ([`ab2ecd2`](https://github.com/umanamente/py-configmodel/commit/ab2ecd277042ed943aa3de545c1e8cca28ed1498))

- Preserve and verify Windows file permissions before writing INI replacements
  ([`3fbfff2`](https://github.com/umanamente/py-configmodel/commit/3fbfff2d7a4633f0420004a6137f7c637b6dc1c6))

- Preserve symlink traversal and exclude nested enums from settings
  ([`9925e76`](https://github.com/umanamente/py-configmodel/commit/9925e7688be8a4db3beeb5b2e634e26b95566097))

- Redact parse errors and distinguish absent metadata defaults from None
  ([`dd235ee`](https://github.com/umanamente/py-configmodel/commit/dd235ee8f8df29af09fddf694079521070d9c945))

- Reject lossy INI output before replacement and preserve file ownership
  ([`900bc55`](https://github.com/umanamente/py-configmodel/commit/900bc55becc77b448cee0191aab4fe0f0c9c7a63))

### Build System

- Unify version metadata and make the documentation build reproducible
  ([`de2a742`](https://github.com/umanamente/py-configmodel/commit/de2a742ad7eb0ad6e2482c4aea1581326944e5b8))

### Chores

- Added badges to Readme
  ([`5190e5a`](https://github.com/umanamente/py-configmodel/commit/5190e5abcab5a26fc13e1d4c5ec024a2af265c64))

### Continuous Integration

- Test supported runtimes and the wheel before master-only releases
  ([`f7a2372`](https://github.com/umanamente/py-configmodel/commit/f7a23729f26b630431654417110004da1de44bd8))

### Documentation

- Publish migration examples and check typed API usage against a built wheel
  ([`526cc7f`](https://github.com/umanamente/py-configmodel/commit/526cc7ff5a6bbd7d139e6a967ad5b1949f44ec4f))

### Features

- Batch setting changes, refresh snapshots and generate safe templates
  ([`a4a292b`](https://github.com/umanamente/py-configmodel/commit/a4a292b743c8f7f4f99b3287d1da827c20a29682))

- Validate typed INI values and support environment overrides and read-only models
  ([`85556ff`](https://github.com/umanamente/py-configmodel/commit/85556ff833765c93053c9b37dada97d99bdd0981))

### Refactoring

- Route diagnostics through logging and isolate serializer tests
  ([`f8e21ae`](https://github.com/umanamente/py-configmodel/commit/f8e21ae1b1ac31084414054e0295764042a7893d))


## v0.2.1 (2024-07-28)

### Fix

* fix: config_file decorator creates config related to the script directory, not in current directory ([`d16057d`](https://github.com/umanamente/py-configmodel/commit/d16057d1713dfb3003c9a01302ae070e9be38236))

## v0.2.0 (2024-07-27)

### Chore

* chore(coverage): added Codecov and Code Climate ([`0a585b8`](https://github.com/umanamente/py-configmodel/commit/0a585b8a5b4c4af6451c72367ccc95fb68594b88))

* chore: Send coverage report to Coveralls after all checks completed ([`d8f767d`](https://github.com/umanamente/py-configmodel/commit/d8f767d245bdac1d6a7309814440c5c2bfd8bcdf))

* chore: Skip build setup steps if version was not changed ([`86d2c8d`](https://github.com/umanamente/py-configmodel/commit/86d2c8d58081188d50460da6a11092e8361b2ff2))

* chore: Run tests for multiple python versions ([`8258249`](https://github.com/umanamente/py-configmodel/commit/8258249a1a3f15d241bcbfbfd3bcc8ff20940165))

### Documentation

* docs: readme cleanup ([`8dba323`](https://github.com/umanamente/py-configmodel/commit/8dba3233fd6d07d4ca2397358cb38521c11f200d))

* docs: Update pypi badge color (blue) ([`feb756a`](https://github.com/umanamente/py-configmodel/commit/feb756aed73599efa40859f5a3d4069e01c71ee9))

* docs: Set coveralls badge branch to &#34;master&#34; in README.rst ([`5fcbfb7`](https://github.com/umanamente/py-configmodel/commit/5fcbfb7d5f77f4f493a91cc82089177027f224e6))

### Feature

* feat: support annotated fields without default values ([`f4bf2dd`](https://github.com/umanamente/py-configmodel/commit/f4bf2dd2df320d3ae8453a4353c29de49fdb95be))

### Refactor

* refactor: added tests, improved coverage ([`9dff209`](https://github.com/umanamente/py-configmodel/commit/9dff20937ddacef03ac0b6808c855d40e61203ff))

* refactor: added tests, improved coverage ([`cbd80e7`](https://github.com/umanamente/py-configmodel/commit/cbd80e79a2a11580e3ec89b7f1b8aafec4af3349))

* refactor: using assert instead of unreachable exception ([`11444cb`](https://github.com/umanamente/py-configmodel/commit/11444cbcc2501d1bc0388fe445559178e525261b))

* refactor: replaced unreachable exceptions with asserts ([`b2cdc88`](https://github.com/umanamente/py-configmodel/commit/b2cdc8842a628fe477bcf0e72c387451da118297))

## v0.1.2 (2024-01-16)

### Chore

* chore: Fixed semantic-release condition (don&#39;t attempt to publish to PYPI if version wasn&#39;t changed) ([`dcd5d93`](https://github.com/umanamente/py-configmodel/commit/dcd5d93bd9f5903a7b6d6deefaf81370229a4431))

* chore: Run unit tests with coverage in GH Actions ([`5acc851`](https://github.com/umanamente/py-configmodel/commit/5acc8512bc53ac1d6684665b5847c4ba86c03fcc))

### Fix

* fix: If default values were removed from ini file during execution, write default values again.
test: Added tests and improved coverage
docs: Docs theme tweaks ([`05d5de2`](https://github.com/umanamente/py-configmodel/commit/05d5de2b07dce1f342ee07bda924e453477b7458))

## v0.1.1 (2024-01-15)

### Fix

* fix: Changed Changelog format (rst to md) to make it compatible with semantic-release ([`3ad98f0`](https://github.com/umanamente/py-configmodel/commit/3ad98f0d7dd4410e44c5b755ae8082fa9a3f9e0c))

## v0.1.0 (2024-01-15)

### Feature

* feat: First version ([`9a11678`](https://github.com/umanamente/py-configmodel/commit/9a11678a2420a17dd4215210b40acc69e11b39e5))
