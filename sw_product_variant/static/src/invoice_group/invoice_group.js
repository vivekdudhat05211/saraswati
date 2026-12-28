import { patch } from "@web/core/utils/patch";
import { formatFloat, formatMonetary } from "@web/views/fields/formatters";
import { SectionAndNoteListRenderer } from "@account/components/section_and_note_fields_backend/section_and_note_fields_backend";
import { ProductLabelSectionAndNoteField } from "@account/components/product_label_section_and_note_field/product_label_section_and_note_field";

const isInvoiceLine = (record) => record.resModel === "account.move.line";
const isVariantGroup = (record) => isInvoiceLine(record) && record.data.variant_group_size > 1;

patch(SectionAndNoteListRenderer.prototype, {
    getRowClass(record) {
        const classes = super.getRowClass(record);
        return isInvoiceLine(record) && record.data.variant_group_hidden ? `${classes} d-none` : classes;
    },

    getFormattedValue(column, record) {
        if (isVariantGroup(record)) {
            const { variant_group_qty, variant_group_amount, currency_id } = record.data;
            if (column.name === "quantity") {
                return formatFloat(variant_group_qty);
            }
            if (column.name === "price_subtotal") {
                return formatMonetary(variant_group_amount, { currencyId: currency_id?.id });
            }
        }
        return super.getFormattedValue(...arguments);
    },
});

patch(ProductLabelSectionAndNoteField.prototype, {
    get productName() {
        const { record } = this.props;
        return (isVariantGroup(record) && record.data.variant_group_title) || super.productName;
    },

    get label() {
        const { record } = this.props;
        return (isVariantGroup(record) && record.data.variant_group_label) || super.label;
    },
});
