import { patch } from "@web/core/utils/patch";
import { rpc } from "@web/core/network/rpc";
import { onMounted, useState, useSubEnv } from "@odoo/owl";
import { formatCurrency } from "@web/core/currency";
import { ProductConfiguratorDialog } from "@sale/js/product_configurator_dialog/product_configurator_dialog";
import { Product } from "@sale/js/product/product";
import { SaleOrderLineProductField } from "@sale/js/sale_product_field";

const isVariantPtal = (ptal) =>
    ptal.create_variant === "always" && !ptal.attribute_values.some((v) => v.is_custom);

/** Every combination of the values of the given attribute lines. */
const getCombinations = (ptals) =>
    ptals.reduce(
        (combinations, ptal) => combinations.flatMap((c) => ptal.attribute_values.map((v) => [...c, v])),
        [[]]
    );

/** Quantity typed by the user: at least 1 when it is empty or not valid. */
const readQty = (ev, parse) => {
    const value = parse(ev.target.value);
    const qty = value > 0 ? value : 1;
    ev.target.value = qty;
    return qty;
};

patch(ProductConfiguratorDialog.prototype, {
    setup() {
        super.setup(...arguments);
        this.updateCombinationsUrl = "/sw_product_variant/update_combinations";
        // picks: { [comboKey]: { ptavIds, label, html_color, selected, qty, price, id, excluded, values } }
        this.multi = useState({ ptalIds: [], picks: {}, isSet: false, setQty: 1 });
        useSubEnv({ multiVariant: this.multi });
        // once the products are loaded: resolve the variant (and so its photo) of every card,
        // without blocking the dialog
        onMounted(() => {
            const missing = Object.values(this.multi.picks).filter((pick) => !pick.id && !pick.excluded);
            this._refreshPicks(missing).catch(() => {});
        });
    },

    //#region Loading

    async _loadData(onlyMainProduct) {
        const data = await super._loadData(...arguments);
        if (!this.props.edit) {
            this._createPicks(data.products[0]);
        }
        return data;
    },

    _createPicks(main) {
        const ptals = main.attribute_lines.filter(isVariantPtal);
        const combinations = getCombinations(ptals);
        if (combinations.length <= 1) {
            return;
        }
        this.multi.ptalIds = ptals.map((ptal) => ptal.id);
        const currentKey = ptals.flatMap((ptal) => ptal.selected_attribute_value_ids).join("-");
        for (const combination of combinations) {
            const pick = this._createPick(main, combination);
            const key = pick.ptavIds.join("-");
            if (key === currentKey) {
                Object.assign(pick, { selected: true, qty: main.quantity || 1, price: main.price, id: main.id });
            }
            this.multi.picks[key] = pick;
        }
    },

    _createPick(main, combination) {
        return {
            ptavIds: combination.map((v) => v.id),
            label: combination.map((v) => v.name).join(" / "),
            html_color: combination.find((v) => v.html_color)?.html_color,
            selected: false,
            qty: 1,
            price: 0,
            id: false,
            excluded: this._isCombinationExcluded(main, combination),
        };
    },

    _isCombinationExcluded(main, combination) {
        const ids = combination.map((v) => v.id);
        const exclusions = main.exclusions || {};
        return (
            combination.some((v) => v.excluded) ||
            ids.some((id) => (exclusions[id] || []).some((excludedId) => ids.includes(excludedId))) ||
            (main.archived_combinations || []).some(
                (archived) => archived.length === ids.length && ids.every((id) => archived.includes(id))
            )
        );
    },

    /** Get the variant, price and photo of the given cards, in one request. */
    async _refreshPicks(picks) {
        if (!picks.length) {
            return;
        }
        const main = this.state.products[0];
        const otherPtavIds = main.attribute_lines
            .filter((ptal) => !this.multi.ptalIds.includes(ptal.id))
            .flatMap((ptal) => ptal.selected_attribute_value_ids);
        const results = await rpc(this.updateCombinationsUrl, {
            combinations: picks.map((pick) => ({
                ptav_ids: [...pick.ptavIds, ...otherPtavIds],
                quantity: pick.qty,
            })),
            product_template_id: main.product_tmpl_id,
            currency_id: this.currency.id,
            so_date: this.props.soDate,
            product_uom_id: main.uom?.id,
            company_id: this.props.companyId,
            pricelist_id: this.props.pricelistId,
            ...this._getAdditionalRpcParams(),
        });
        picks.forEach((pick, index) => {
            const values = results[index];
            Object.assign(pick, { price: parseFloat(values.price), id: values.id, values });
        });
    },

    //#endregion

    //#region Display

    get isMultiVariant() {
        return this.multi.ptalIds.length > 0;
    },

    get multiTitle() {
        return this.state.products[0].attribute_lines
            .filter((ptal) => this.multi.ptalIds.includes(ptal.id))
            .map((ptal) => ptal.attribute.name)
            .join(" / ");
    },

    get multiRows() {
        return Object.entries(this.multi.picks).map(([key, pick]) => ({ key, pick }));
    },

    get selectedPicks() {
        return Object.values(this.multi.picks).filter((pick) => pick.selected);
    },

    get multiSelectedCount() {
        return this.selectedPicks.length;
    },

    get multiTotalQty() {
        return this.selectedPicks.reduce((total, pick) => total + pick.qty, 0);
    },

    multiImage(pick) {
        const id = pick.id || this.state.products[0].id;
        return `/web/image/product.product/${id}/image_128`;
    },

    formatMultiPrice(value) {
        return formatCurrency(value, this.currency.id);
    },

    getFormattedTotal() {
        if (!this.isMultiVariant) {
            return super.getFormattedTotal(...arguments);
        }
        const optional = this.state.products.slice(1).reduce((total, p) => total + p.price * p.quantity, 0);
        const variants = this.selectedPicks.reduce((total, pick) => total + pick.price * pick.qty, 0);
        return formatCurrency(variants + optional, this.currency.id);
    },

    isPossibleConfiguration() {
        if (this.isMultiVariant) {
            return this.multiSelectedCount > 0;
        }
        return super.isPossibleConfiguration(...arguments);
    },

    //#endregion

    //#region Variant cards

    async onToggleVariant(key) {
        const pick = this.multi.picks[key];
        if (pick.excluded) {
            return;
        }
        pick.selected = !pick.selected;
        if (pick.selected) {
            pick.qty = this.multi.isSet ? this.multi.setQty : Math.max(1, pick.qty);
            await this._refreshPicks([pick]);
        }
    },

    async onVariantQty(key, ev) {
        await this._setVariantQty(key, readQty(ev, parseFloat));
    },

    async onVariantQtyStep(key, delta) {
        await this._setVariantQty(key, Math.max(1, this.multi.picks[key].qty + delta));
    },

    async _setVariantQty(key, qty) {
        const pick = this.multi.picks[key];
        pick.qty = qty;
        if (pick.selected) {
            await this._refreshPicks([pick]);
        }
    },

    //#endregion

    //#region SET mode
    // Switching it on selects every available variant; afterwards the set quantity is applied
    // only to the variants that are still selected.

    async onToggleSet() {
        this.multi.isSet = !this.multi.isSet;
        if (this.multi.isSet) {
            for (const pick of Object.values(this.multi.picks).filter((p) => !p.excluded)) {
                pick.selected = true;
            }
            await this._setSetQty(this.multi.setQty);
        }
    },

    async onSetQty(ev) {
        await this._setSetQty(readQty(ev, (value) => parseInt(value, 10)));
    },

    async onSetQtyStep(delta) {
        await this._setSetQty(Math.max(1, this.multi.setQty + delta));
    },

    async _setSetQty(qty) {
        this.multi.setQty = qty;
        for (const pick of this.selectedPicks) {
            pick.qty = qty;
        }
        await this._refreshPicks(this.selectedPicks);
    },

    //#endregion

    //#region Confirm

    async onConfirm(options) {
        if (!this.isMultiVariant) {
            return super.onConfirm(...arguments);
        }
        const picks = this.selectedPicks;
        if (!picks.length) {
            return;
        }
        await this._refreshPicks(picks.filter((pick) => !pick.values));
        const variants = picks.map((pick) => this._getVariantProduct(pick));
        const split = picks.map((pick) => ({ product_id: pick.values.id, name: pick.label, qty: pick.qty }));
        const lineProduct = { ...variants[0], quantity: split.reduce((total, item) => total + item.qty, 0) };
        // 4th argument: one product per selected variant, for callers that don't merge them in one line
        await this.props.save(lineProduct, this.state.products.slice(1), options, variants);
        if (split.length > 1 && this.props.splitRecord) {
            await this.props.splitRecord.update({
                variant_split: split,
                product_uom_qty: lineProduct.quantity,
            });
        }
        this.props.close();
    },

    /** The main product of the popup, as the variant of the given card. */
    _getVariantProduct(pick) {
        const product = JSON.parse(JSON.stringify(this.state.products[0]));
        Object.assign(product, pick.values, { quantity: pick.qty });
        for (const ptal of product.attribute_lines) {
            if (this.multi.ptalIds.includes(ptal.id)) {
                ptal.selected_attribute_value_ids = ptal.attribute_values
                    .map((v) => v.id)
                    .filter((id) => pick.ptavIds.includes(id));
            }
        }
        return product;
    },

    //#endregion
});

patch(Product.prototype, {
    shouldShowPtal(ptal) {
        if (this.isMainProduct && this.env.multiVariant?.ptalIds.includes(ptal.id)) {
            return false;
        }
        return super.shouldShowPtal(...arguments);
    },
});

ProductConfiguratorDialog.props = {
    ...ProductConfiguratorDialog.props,
    splitRecord: { type: Object, optional: true },
};

patch(SaleOrderLineProductField.prototype, {
    _getAdditionalDialogProps() {
        return {
            ...super._getAdditionalDialogProps(...arguments),
            splitRecord: this.props.record,
        };
    },
});
