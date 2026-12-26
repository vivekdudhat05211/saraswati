import { patch } from "@web/core/utils/patch";
import { formatFloat, formatMonetary } from "@web/views/fields/formatters";
import { SectionAndNoteListRenderer } from "@account/components/section_and_note_fields_backend/section_and_note_fields_backend";
import { ProductLabelSectionAndNoteField } from "@account/components/product_label_section_and_note_field/product_label_section_and_note_field";

const isGroup = (record) => record.resModel === "account.move.line" && (record.data.ie_group_size || 0) > 1;

patch(SectionAndNoteListRenderer.prototype, {
    getRowClass(record) {
        const classes = super.getRowClass(record);
        return record.resModel === "account.move.line" && record.data.ie_hide_row ? `${classes} d-none` : classes;
    },

    getFormattedValue(column, record) {
        if (isGroup(record)) {
            if (column.name === "quantity") {
                return formatFloat(record.data.ie_group_qty);
            }
            if (column.name === "price_subtotal") {
                const currency = record.data.currency_id;
                return formatMonetary(record.data.ie_group_amount, {
                    currencyId: currency && (currency.id ?? currency[0]),
                });
            }
        }
        return super.getFormattedValue(...arguments);
    },
});

patch(ProductLabelSectionAndNoteField.prototype, {
    get productName() {
        const data = this.props.record.data;
        return (this.props.record.resModel === "account.move.line" && data.ie_group_size > 1 && data.ie_group_title)
            || super.productName;
    },

    get label() {
        const data = this.props.record.data;
        return (this.props.record.resModel === "account.move.line" && data.ie_group_size > 1 && data.ie_group_label)
            || super.label;
    },
});
