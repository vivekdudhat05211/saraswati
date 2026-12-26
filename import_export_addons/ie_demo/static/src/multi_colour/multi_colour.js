import { patch } from "@web/core/utils/patch";
import { rpc } from "@web/core/network/rpc";
import { useState, useSubEnv } from "@odoo/owl";
import { formatCurrency } from "@web/core/currency";
import { ProductConfiguratorDialog } from "@sale/js/product_configurator_dialog/product_configurator_dialog";
import { Product } from "@sale/js/product/product";
import { SaleOrderLineProductField } from "@sale/js/sale_product_field";

const isVariantPtal = (ptal) =>
    ptal.create_variant === "always" && !ptal.attribute_values.some((v) => v.is_custom);

patch(ProductConfiguratorDialog.prototype, {
    setup() {
        super.setup(...arguments);
        // picks: { [comboKey]: { ptavIds, label, html_color, selected, qty, price, id, excluded, values } }
        this.multi = useState({ ptalIds: [], picks: {}, isSet: false, setQty: 1 });
        useSubEnv({ ieMulti: this.multi });
    },

    async _loadData(onlyMainProduct) {
        const data = await super._loadData(...arguments);
        if (!this.props.edit) {
            const main = data.products[0];
            const ptals = main.attribute_lines.filter(isVariantPtal);
            // every combination of the values of all the variant attributes
            let combos = [[]];
            for (const ptal of ptals) {
                combos = combos.flatMap((c) => ptal.attribute_values.map((v) => [...c, v]));
            }
            if (combos.length > 1) {
                this.multi.ptalIds = ptals.map((p) => p.id);
                const current = ptals.flatMap((p) => p.selected_attribute_value_ids).join("-");
                for (const combo of combos) {
                    const ids = combo.map((v) => v.id);
                    const key = ids.join("-");
                    const colour = combo.find((v) => v.html_color);
                    const pick = {
                        ptavIds: ids, label: combo.map((v) => v.name).join(" / "),
                        html_color: colour && colour.html_color,
                        selected: false, qty: 1, price: 0, id: false,
                        excluded: this._multiIsExcluded(main, combo),
                    };
                    if (key === current) {
                        Object.assign(pick, { selected: true, qty: main.quantity || 1, price: main.price, id: main.id });
                    }
                    this.multi.picks[key] = pick;
                }
                // resolve the variant (and so its photo) of every row, without blocking the dialog
                for (const [key, pick] of Object.entries(this.multi.picks)) {
                    if (!pick.id && !pick.excluded) {
                        this._multiRefresh(key).catch(() => {});
                    }
                }
            }
        }
        return data;
    },

    _multiIsExcluded(main, combo) {
        const ids = combo.map((v) => v.id);
        if (combo.some((v) => v.excluded)) {
            return true;
        }
        const excl = main.exclusions || {};
        if (ids.some((a) => (excl[a] || []).some((b) => ids.includes(b)))) {
            return true;
        }
        return (main.archived_combinations || []).some(
            (c) => c.length === ids.length && ids.every((i) => c.includes(i))
        );
    },

    get isMultiColour() {
        return this.multi.ptalIds.length > 0;
    },

    get multiTitle() {
        const names = this.state.products[0].attribute_lines
            .filter((p) => this.multi.ptalIds.includes(p.id))
            .map((p) => p.attribute.name);
        return names.join(" & ") + " & quantities";
    },

    get multiRows() {
        return Object.entries(this.multi.picks).map(([key, pick]) => ({ key, pick }));
    },

    get multiSelectedCount() {
        return Object.values(this.multi.picks).filter((p) => p.selected).length;
    },

    get multiTotalQty() {
        return Object.values(this.multi.picks).reduce((s, p) => s + (p.selected ? p.qty : 0), 0);
    },

    multiImage(pick) {
        const id = pick.id || this.state.products[0].id;
        return `/web/image/product.product/${id}/image_128`;
    },

    formatMultiPrice(value) {
        return formatCurrency(value, this.currency.id);
    },

    _multiCombination(key) {
        const main = this.state.products[0];
        return [
            ...this.multi.picks[key].ptavIds,
            ...main.attribute_lines
                .filter((p) => !this.multi.ptalIds.includes(p.id))
                .flatMap((p) => p.selected_attribute_value_ids),
        ];
    },

    async _multiRefresh(key) {
        const pick = this.multi.picks[key];
        const main = this.state.products[0];
        const values = await rpc(this.updateCombinationUrl, {
            product_template_id: main.product_tmpl_id,
            ptav_ids: this._multiCombination(key),
            currency_id: this.currency.id,
            so_date: this.props.soDate,
            quantity: pick.qty,
            product_uom_id: main.uom?.id,
            company_id: this.props.companyId,
            pricelist_id: this.props.pricelistId,
            ...this._getAdditionalRpcParams(),
        });
        pick.price = parseFloat(values.price);
        pick.id = values.id;
        pick.values = values;
    },

    async onToggleColour(key) {
        const pick = this.multi.picks[key];
        if (pick.excluded) {
            return;
        }
        pick.selected = !pick.selected;
        if (pick.selected) {
            if (this.multi.isSet) {
                pick.qty = this.multi.setQty;
            }
            if (!pick.qty || pick.qty < 1) {
                pick.qty = 1;
            }
            await this._multiRefresh(key);
        }
    },

    async onToggleSet() {
        this.multi.isSet = !this.multi.isSet;
        if (this.multi.isSet) {
            await this._multiApplySet(true);
        }
    },

    async onSetQty(ev) {
        let qty = parseInt(ev.target.value, 10);
        if (!(qty > 0)) {
            qty = 1;
        }
        ev.target.value = qty;
        await this._multiSetQty(qty);
    },

    async onSetQtyStep(delta) {
        await this._multiSetQty(Math.max(1, (this.multi.setQty || 1) + delta));
    },

    async _multiSetQty(qty) {
        this.multi.setQty = qty;
        await this._multiApplySet(false);
    },

    // SET mode: switching it on selects every available variant; afterwards the set
    // quantity is applied only to the variants that are still selected.
    async _multiApplySet(selectAll) {
        const jobs = [];
        for (const [key, pick] of Object.entries(this.multi.picks)) {
            if (pick.excluded) {
                continue;
            }
            if (selectAll) {
                pick.selected = true;
            }
            if (!pick.selected) {
                continue;
            }
            pick.qty = this.multi.setQty;
            jobs.push(this._multiRefresh(key));
        }
        await Promise.all(jobs);
    },

    async onColourQty(key, ev) {
        const pick = this.multi.picks[key];
        let qty = parseFloat(ev.target.value);
        if (!(qty > 0)) {
            qty = 1;
        }
        pick.qty = qty;
        ev.target.value = qty;
        if (pick.selected) {
            await this._multiRefresh(key);
        }
    },

    async onColourQtyStep(key, delta) {
        const pick = this.multi.picks[key];
        pick.qty = Math.max(1, (pick.qty || 1) + delta);
        if (pick.selected) {
            await this._multiRefresh(key);
        }
    },

    isPossibleConfiguration() {
        if (this.isMultiColour) {
            return this.multiSelectedCount > 0;
        }
        return super.isPossibleConfiguration(...arguments);
    },

    getFormattedTotal() {
        if (this.isMultiColour) {
            const optional = this.state.products.slice(1).reduce((s, p) => s + p.price * p.quantity, 0);
            const colours = Object.values(this.multi.picks).reduce(
                (s, p) => s + (p.selected ? p.price * p.qty : 0), 0);
            return formatCurrency(colours + optional, this.currency.id);
        }
        return super.getFormattedTotal(...arguments);
    },

    async onConfirm(options) {
        if (!this.isMultiColour) {
            return super.onConfirm(...arguments);
        }
        if (!this.multiSelectedCount) {
            return;
        }
        const main = this.state.products[0];
        const others = this.state.products.slice(1);
        const variants = [];
        for (const [key, pick] of Object.entries(this.multi.picks)) {
            if (!pick.selected) {
                continue;
            }
            if (!pick.values) {
                await this._multiRefresh(key);
            }
            const clone = JSON.parse(JSON.stringify(main));
            Object.assign(clone, pick.values, { quantity: pick.qty, ieLabel: pick.label });
            for (const ptal of clone.attribute_lines) {
                if (this.multi.ptalIds.includes(ptal.id)) {
                    ptal.selected_attribute_value_ids = ptal.attribute_values
                        .map((v) => v.id)
                        .filter((id) => pick.ptavIds.includes(id));
                }
            }
            variants.push(clone);
        }
        const split = variants.map((v) => ({ product_id: v.id, name: v.ieLabel, qty: v.quantity }));
        const lineProduct = variants[0];
        lineProduct.quantity = split.reduce((sum, i) => sum + i.qty, 0);
        await this.props.save(lineProduct, others, options);
        if (variants.length > 1 && this.props.ieRecord) {
            await this.props.ieRecord.update({
                ie_variant_split: split,
                product_uom_qty: lineProduct.quantity,
            });
        }
        this.props.close();
    },
});

patch(Product.prototype, {
    shouldShowPtal(ptal) {
        if (this.isMainProduct && this.env.ieMulti?.ptalIds.includes(ptal.id)) {
            return false;
        }
        return super.shouldShowPtal(...arguments);
    },
});

ProductConfiguratorDialog.props = {
    ...ProductConfiguratorDialog.props,
    ieRecord: { type: Object, optional: true },
};

patch(SaleOrderLineProductField.prototype, {
    _getAdditionalDialogProps() {
        return {
            ...super._getAdditionalDialogProps(...arguments),
            ieRecord: this.props.record,
        };
    },
});
