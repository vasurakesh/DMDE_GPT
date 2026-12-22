import "@univerjs/preset-sheets-core/lib/index.css";
import "@univerjs/preset-sheets-conditional-formatting/lib/index.css";
import "@univerjs/preset-sheets-data-validation/lib/index.css";
import "@univerjs/preset-sheets-filter/lib/index.css";
import "@univerjs/preset-sheets-find-replace/lib/index.css";
import "@univerjs/preset-sheets-sort/lib/index.css";

import { UniverSheetsConditionalFormattingPreset } from "@univerjs/preset-sheets-conditional-formatting";
import conditionalText from "@univerjs/preset-sheets-conditional-formatting/locales/en-US";
import { UniverSheetsCorePreset } from "@univerjs/preset-sheets-core";
import coreText from "@univerjs/preset-sheets-core/locales/en-US";
import { UniverSheetsDataValidationPreset } from "@univerjs/preset-sheets-data-validation";
import validationText from "@univerjs/preset-sheets-data-validation/locales/en-US";
import { UniverSheetsFilterPreset } from "@univerjs/preset-sheets-filter";
import filterText from "@univerjs/preset-sheets-filter/locales/en-US";
import { UniverSheetsFindReplacePreset } from "@univerjs/preset-sheets-find-replace";
import findText from "@univerjs/preset-sheets-find-replace/locales/en-US";
import { UniverSheetsSortPreset } from "@univerjs/preset-sheets-sort";
import sortText from "@univerjs/preset-sheets-sort/locales/en-US";
import { createUniver, type FUniver, type IWorkbookData, LocaleType, mergeLocales } from "@univerjs/presets";

export type { FUniver, IWorkbookData };

/** Puts the spreadsheet into an element. Everything it needs is in our own files. */
export function openWorkbook(container: HTMLElement, data: IWorkbookData, { canEdit, dark }: { canEdit: boolean; dark: boolean }) {
  const { univer, univerAPI } = createUniver({
    locale: LocaleType.EN_US,
    locales: { [LocaleType.EN_US]: mergeLocales(coreText, sortText, filterText, findText, conditionalText, validationText) },
    darkMode: dark,
    presets: [
      UniverSheetsCorePreset({ container, header: canEdit, toolbar: canEdit, contextMenu: canEdit, disableAutoFocus: true }),
      UniverSheetsSortPreset(),
      UniverSheetsFilterPreset(),
      UniverSheetsFindReplacePreset(),
      UniverSheetsConditionalFormattingPreset(),
      UniverSheetsDataValidationPreset(),
    ],
  });
  // It changes what it is given, and the page still needs the first state.
  const workbook = univerAPI.createWorkbook(structuredClone(data));
  if (!canEdit) void workbook.getWorkbookPermission().setReadOnly();
  return { univer, api: univerAPI };
}
