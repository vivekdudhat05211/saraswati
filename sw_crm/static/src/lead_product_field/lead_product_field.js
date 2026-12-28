import { serializeDateTime } from "@web/core/l10n/dates";
import { registry } from "@web/core/registry";
import { ProductConfiguratorDialog } from "@sale/js/product_configurator_dialog/product_configurator_dialog";
import { SaleOrderLineProductField, saleOrderLineProductField } from "@sale/js/sale_product_field";
import { getSelectedCustomPtav } from "@sale/js/sale_utils";

/** The product popup of the sale orders, with purchase prices. */
export class LeadProductConfiguratorDialog extends ProductConfiguratorDialog {
    static props = {
        ...ProductConfiguratorDialog.props,
        vendorId: { type: [Number, Boolean], optional: true },
    };

    _getAdditionalRpcParams() {
        return { ...super._getAdditionalRpcParams(), lead_vendor_id: this.props.vendorId };
    }
}

/** Choices that are not part of the variant: they are kept in the description. */
function getExtraDescription(product) {
    const lines = [];
    for (const ptal of product.attribute_lines || []) {
        const custom = getSelectedCustomPtav(ptal);
        if (ptal.create_variant !== "no_variant" && !custom) {
            continue;
        }
        const names = ptal.attribute_values
            .filter((value) => ptal.selected_attribute_value_ids.includes(value.id))
            .map((value) => (value.id === custom?.id && ptal.customValue) || value.name);
        if (names.length) {
            lines.push(`${ptal.attribute.name}: ${names.join(", ")}`);
        }
    }
    return lines.join("\n");
}

export class LeadProductField extends SaleOrderLineProductField {
    get isProductClickable() {
        return this.props.readonlyField;
    }

    get isCombo() {
        return false;
    }

    async _onProductTemplateUpdate() {
        const template = this.props.record.data.product_template_id;
        const result = await this.orm.call("product.template", "get_single_product_variant", [template.id], {
            context: this.context,
        });
        if (result.product_id) {
            await this.props.record.update({
                product_id: { id: result.product_id, display_name: result.product_name },
            });
        } else {
            await this._openProductConfigurator();
        }
    }

    async _openProductConfigurator(edit = false) {
        const record = this.props.record;
        const lead = record.model.root;
        const lines = lead.data.product_line_ids;
        this.dialog.add(LeadProductConfiguratorDialog, {
            productTemplateId: record.data.product_template_id.id,
            ptavIds: edit ? [...this._getVariantPtavIds(record.data)] : [],
            customPtavs: [],
            quantity: record.data.product_qty || 1,
            productUOMId: (edit && record.data.product_uom_id?.id) || undefined,
            companyId: lead.data.company_id?.id || undefined,
            currencyId: record.data.currency_id?.id || undefined,
            soDate: serializeDateTime(luxon.DateTime.now()),
            vendorId: lead.data.partner_id?.id || false,
            edit,
            // one line per selected variant: the RFQ is made of variants
            save: (mainProduct, optionalProducts, _options, variants) =>
                this._applyProducts(lines, record, [...(variants || [mainProduct]), ...optionalProducts]),
            discard: () => lines.delete(record),
        });
    }

    /** The first product goes on the given line, the others on new lines below it. */
    async _applyProducts(lines, record, products) {
        const index = lines.records.indexOf(record);
        const records = [record];
        for (let i = 1; i < products.length; i++) {
            records.push(await lines.addNewRecordAtIndex(index + i - 1, { mode: "readonly" }));
        }
        await Promise.all(products.map((product, i) => this._applyProduct(records[i], product)));
        await lines.leaveEditMode();
    }

    async _applyProduct(record, product) {
        const values = {
            product_id: { id: product.id, display_name: product.display_name },
            product_qty: product.quantity,
        };
        if (product.uom) {
            values.product_uom_id = product.uom;
        }
        await record._update(values);
        const extra = getExtraDescription(product);
        if (extra) {
            await record._update({ name: `${record.data.name}\n${extra}` });
        }
    }
}

registry.category("fields").add("lead_product_many2one", {
    ...saleOrderLineProductField,
    component: LeadProductField,
    fieldDependencies: [
        { name: "is_configurable_product", type: "boolean" },
        { name: "product_template_attribute_value_ids", type: "many2many" },
    ],
});
