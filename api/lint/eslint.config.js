// ESLint flat config for code submitted to /roast. Always passed explicitly with --config,
// so it works no matter which temp folder the code is written to.
import js from "@eslint/js";
import { defineConfig } from "eslint/config";
import globals from "globals";
import tseslint from "typescript-eslint";

// Pasted code is usually a fragment, so top-level declarations are treated as "exported":
// .js/.ts files are linted as scripts, where top-level names are globals, and vars: "local"
// skips globals. So `function sum() {}` is not flagged just because nothing calls it, while
// unused variables inside functions are still errors.
// Code that uses import/export is written as .mjs/.mts by app/linters.py and linted as a module
// (where top-level unused names ARE reported, as in a real module).
const unusedVars = ["error", { vars: "local", args: "after-used" }];

const strictRules = {
  eqeqeq: "error",
  "no-var": "error",
  "prefer-const": "error",
  "no-unused-vars": unusedVars,
  "array-callback-return": "error",
  "consistent-return": "error",
};

export default defineConfig([
  {
    files: ["**/*.js", "**/*.mjs", "**/*.ts", "**/*.mts"],
    extends: [js.configs.recommended],
    languageOptions: {
      ecmaVersion: "latest",
      sourceType: "module",
      globals: { ...globals.browser, ...globals.node },
    },
    rules: strictRules,
  },
  {
    files: ["**/*.ts", "**/*.mts"],
    extends: [tseslint.configs.recommended],
    rules: {
      // The core rule misreports type-only usages in TS; use the type-aware equivalent instead.
      "no-unused-vars": "off",
      "@typescript-eslint/no-unused-vars": unusedVars,
    },
  },
  {
    // Must come last: typescript-eslint's preset sets sourceType "module" for TS files.
    files: ["**/*.js", "**/*.ts"],
    languageOptions: { sourceType: "script" },
  },
  {
    // .jsx/.tsx (repo files only) are always modules with JSX enabled.
    files: ["**/*.jsx", "**/*.tsx"],
    extends: [js.configs.recommended],
    languageOptions: {
      ecmaVersion: "latest",
      sourceType: "module",
      globals: { ...globals.browser, ...globals.node },
      parserOptions: { ecmaFeatures: { jsx: true } },
    },
    rules: strictRules,
  },
  {
    files: ["**/*.tsx"],
    extends: [tseslint.configs.recommended],
    rules: { "no-unused-vars": "off", "@typescript-eslint/no-unused-vars": unusedVars },
  },
  {
    // ESLint 9's core scope analysis doesn't count <Component /> as a use, so without
    // eslint-plugin-react every imported component would be reported as unused (a false finding).
    files: ["**/*.jsx"],
    rules: { "no-unused-vars": "off" },
  },
]);
