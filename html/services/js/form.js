function showEditForm(model) {
    return $('#form-edit-services').kendoForm({
        orientation: 'vertical',
        formData: model,
        layout: 'grid',
        grid: { cols: 12, gutter: '15px 10px' },
        buttonsTemplate: '',
        items: [
            {
                field: 'name',
                label: 'Name',
                colSpan: 6,
            },
            {
                field: 'alias',
                label: 'Alias',
                colSpan: 6,
            },
            {
                field: 'sep1',
                colSpan: 12,
                label: false,
                editor: "<div class='separator mx-n15'></div>",
            },
            {
                field: 'cost_1',
                label: 'Account Cost',
                editor: 'NumericTextBox',
                editorOptions: {
                    min: 0,
                    step: 0.01,
                    format: "n2",
                },
                colSpan: 4,
            },
            {
                field: 'cost_2',
                label: 'Message Cost',
                editor: 'NumericTextBox',
                editorOptions: {
                    min: 0,
                    step: 0.01,
                    format: "n2",
                },
                colSpan: 4,
            },
            {
                field: 'cost_3',
                label: 'Code Cost',
                editor: 'NumericTextBox',
                editorOptions: {
                    min: 0,
                    step: 0.01,
                    format: "n2",
                },
                colSpan: 4,
            },
            {
                field: 'sep2',
                colSpan: 12,
                label: false,
                editor: "<div class='separator mx-n15'></div>",
            },
            {
                field: 'color_bg',
                label: 'Background',
                editor: function(container, options) {
                    $('<div id="colorBg" name="' + options.field + '" data-bind="value: ' +  options.field + '" data-role="colorpicker" class="k-colorpicker k-picker k-icon-picker k-picker-solid k-picker-md k-rounded-md" role="combobox" aria-keyshortcuts="Enter" aria-label="Current selected color is #d9d9d9" tabindex="0"></div>')
                        .appendTo(container);
                },
                colSpan: 6
            },
            {
                field: 'color_txt',
                label: 'Text Color',
                editor: function(container, options) {
                    $('<div id="colorTxt" name="' + options.field + '" data-bind="value: ' +  options.field + '" data-role="colorpicker" class="k-colorpicker k-picker k-icon-picker k-picker-solid k-picker-md k-rounded-md" role="combobox" aria-keyshortcuts="Enter" aria-label="Current selected color is #424242" tabindex="0"></div>')
                        .appendTo(container);
                },
                colSpan: 6
            },
            {
                field: 'sep3',
                colSpan: 12,
                label: false,
                editor: "<div class='separator mx-n15 mt-n3'></div>",
            },
            {
                field: 'columns',
                label: 'Columns',
                editor: 'MultiSelect',
                editorOptions: {
                    dataSource: new kendo.data.DataSource({
                        data: [
                            {text: 'Starts', value: 'start'},
                            {text: 'Numbers', value: 'number'},
                            {text: 'Codes', value: 'code'},
                            {text: 'Codes, %', value: 'code_pct'},
                            {text: 'Waitings', value: 'waiting'},
                            {text: 'No codes', value: 'no_code'},
                            {text: 'Bads', value: 'bad'},
                            {text: 'Errors 1', value: 'error_1'},
                            {text: 'Errors 2', value: 'error_2'},
                            {text: 'Accounts', value: 'account'},
                            {text: 'Bans', value: 'account_ban'},
                            {text: 'Sent', value: 'sent'},
                            {text: 'Sent, avg', value: 'sent_avg'},
                            {text: 'Delivered', value: 'delivered'},
                            {text: 'Delivered, %', value: 'delivered_pct'},
                            {text: 'Account Cost', value: 'account_cost'},
                            {text: 'Accounts Profit', value: 'account_profit'},
                            {text: 'Code Cost', value: 'code_cost'},
                            {text: 'Code Profit', value: 'code_profit'},
                            {text: 'Message Cost', value: 'message_cost'},
                            {text: 'Messages Profit', value: 'message_profit'}
                        ]
                    }),
                    dataTextField: 'text',
                    dataValueField: 'value',
                    valuePrimitive: true,
                    downArrow: true,
                    animation: false,
                    autoClose: false,
                },
                colSpan: 12,
            },
            {
                field: 'columns_help',
                label: false,
                editor: "<div class='text-muted fs-12 mt-n2'>Accounts Profit = Account Cost x accounts. Code Profit = Code Cost x codes. Messages Profit = Message Cost x sent. Only enabled Profit columns contribute to total income.</div>",
                colSpan: 12,
            },
            {
                field: 'sep4',
                colSpan: 12,
                label: false,
                editor: "<div class='separator mx-n15 mt-n3'></div>",
            },
            {
                field: 'text',
                colSpan: 6,
                label: false,
                editor: "<div class='mt-3'>Enabled:</div>",
            },
            {
                field: 'is_active',
                label: '',
                editor: 'Switch',
                editorOptions: {
                    width: 70,
                },
                colSpan: 6,
            },
            {
                field: 'sep5',
                colSpan: 12,
                label: false,
                editor: "<div class='separator mx-n15 mt-n3'></div>",
            }
        ],
        change: function (e) {},
    });
}
