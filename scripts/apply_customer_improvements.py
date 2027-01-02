from pathlib import Path
import re

main = Path("lib/main.dart")
s = main.read_text()
s = s.replace(
    "import 'package:shared_preferences/shared_preferences.dart';",
    "import 'package:shared_preferences/shared_preferences.dart';\nimport 'package:flutter_contacts/flutter_contacts.dart';"
)
s = s.replace(r";\n              final c", ";\n              final c")
s = s.replace("VoidCallback changed) => Padding(", "[VoidCallback? changed]) => Padding(")
s = s.replace("onChanged: (_) => changed()));", "onChanged: (_) => changed?.call()));")

if "void deleteCustomer(String customerId)" not in s:
    s = s.replace(
        "  void pay(Debt debt, double amount) {\n    debt.paid = (debt.paid + amount).clamp(0, debt.amount).toDouble();\n    save();\n  }",
        "  void pay(Debt debt, double amount) {\n    debt.paid = (debt.paid + amount).clamp(0, debt.amount).toDouble();\n    save();\n  }\n\n  void deleteCustomer(String customerId) {\n    customers.removeWhere((c) => c.id == customerId);\n    debts.removeWhere((d) => d.customerId == customerId);\n    save();\n  }\n\n  void deleteDebt(String debtId) {\n    debts.removeWhere((d) => d.id == debtId);\n    save();\n  }"
    )

s = s.replace(
    """  void deleteCustomer(String customerId) {
    customers.removeWhere((c) => c.id == customerId);
    debts.removeWhere((d) => d.customerId == customerId);
    save();
  }""",
    """  bool deleteCustomer(String customerId) {
    if (debts.any((d) => d.customerId == customerId)) return false;
    customers.removeWhere((c) => c.id == customerId);
    save();
    return true;
  }"""
)

# Data da compra em cada fiado. O campo é opcional (DateTime?) para os
# fiados já salvos no aparelho, que não têm 'purchaseDate' no JSON,
# continuarem carregando sem quebrar; nesses casos a data simplesmente
# não é exibida. Fiados novos gravam a data escolhida no formulário.
_model_patches = [
    (
        "    required this.amount, required this.due, this.paid = 0});",
        "    required this.amount, required this.due, this.paid = 0, this.purchaseDate});",
    ),
    (
        "  DateTime due;\n  double paid;",
        "  DateTime due;\n  double paid;\n  DateTime? purchaseDate;",
    ),
    (
        "'description': description, 'amount': amount, 'due': due.toIso8601String(), 'paid': paid};",
        "'description': description, 'amount': amount, 'due': due.toIso8601String(), 'paid': paid,\n    'purchaseDate': purchaseDate?.toIso8601String()};",
    ),
    (
        "    paid: (j['paid'] as num?)?.toDouble() ?? 0);",
        "    paid: (j['paid'] as num?)?.toDouble() ?? 0,\n    purchaseDate: j['purchaseDate'] == null ? null : DateTime.tryParse(j['purchaseDate'].toString()));",
    ),
    (
        "  void addDebt(String customerId, String description, double amount, DateTime due) {\n"
        "    debts.add(Debt(id: DateTime.now().microsecondsSinceEpoch.toString(),\n"
        "      customerId: customerId, description: description, amount: amount, due: due));",
        "  void addDebt(String customerId, String description, double amount, DateTime due,\n"
        "      {DateTime? purchaseDate}) {\n"
        "    debts.add(Debt(id: DateTime.now().microsecondsSinceEpoch.toString(),\n"
        "      customerId: customerId, description: description, amount: amount, due: due,\n"
        "      purchaseDate: purchaseDate ?? DateTime.now()));",
    ),
]
for _old, _new in _model_patches:
    if _old not in s:
        raise SystemExit(f"Trecho do modelo não localizado para a data da compra: {_old[:60]}")
    s = s.replace(_old, _new, 1)

customers_page = r'''
class CustomersPage extends StatelessWidget {
  const CustomersPage({super.key, required this.store});
  final AppStore store;
  @override
  Widget build(BuildContext context) => store.customers.isEmpty
    ? const Center(child: Text('Nenhum cliente cadastrado. Toque em Cliente para começar.'))
    : ListView(padding: const EdgeInsets.all(12), children: store.customers.map((c) {
      final balance = store.debts.where((d) => d.customerId == c.id).fold(0.0, (s, d) => s + d.balance);
      return Card(color: Colors.white, child: ListTile(
        leading: const CircleAvatar(child: Icon(Icons.person)),
        title: Text(c.name),
        subtitle: Text('${c.phone.isEmpty ? "Sem WhatsApp cadastrado" : c.phone} - Saldo em aberto: ${money.format(balance)}'),
        isThreeLine: true,
        trailing: Row(mainAxisSize: MainAxisSize.min, children: [
          Text(money.format(balance), style: const TextStyle(fontWeight: FontWeight.w600)),
          IconButton(
            tooltip: 'Adicionar fiado',
            icon: const Icon(Icons.add_card, color: Color(0xFF138442)),
            onPressed: () => _addDebt(context, store, initialCustomerId: c.id),
          ),
          IconButton(
            tooltip: 'Excluir cliente',
            icon: const Icon(Icons.delete_forever_outlined, color: Colors.red),
            onPressed: () => _confirmDeleteCustomer(context, store, c, balance),
          ),
        ]),
        onTap: () => showDialog(context: context, builder: (_) => AlertDialog(
          title: Text(c.name),
          content: Text('WhatsApp / telefone: ${c.phone.isEmpty ? "Não cadastrado" : c.phone} - Saldo em aberto: ${money.format(balance)}'),
          actions: [
            TextButton(onPressed: () => Navigator.pop(context), child: const Text('Fechar')),
            TextButton.icon(
              onPressed: () { Navigator.pop(context); _confirmDeleteCustomer(context, store, c, balance); },
              icon: const Icon(Icons.delete_outline, color: Colors.red),
              label: const Text('Excluir', style: TextStyle(color: Colors.red)),
            ),
            FilledButton.icon(
              onPressed: () { Navigator.pop(context); _addDebt(context, store, initialCustomerId: c.id); },
              icon: const Icon(Icons.add_card),
              label: const Text('Adicionar fiado'),
            ),
          ],
        )),
      ));
    }).toList());
}

Future<void> _confirmDeleteCustomer(BuildContext context, AppStore store, Customer customer, double balance) async {
  final linkedDebts = store.debts.where((d) => d.customerId == customer.id).length;
  final canDelete = linkedDebts == 0;
  final ok = await showDialog<bool>(context: context, builder: (dialogContext) => AlertDialog(
    title: Text(canDelete ? 'Excluir cliente?' : 'Cliente possui fiados'),
    content: Text(canDelete
      ? 'Deseja excluir ${customer.name}? Não será possível desfazer.'
      : 'Não é possível excluir ${customer.name} porque existem ${linkedDebts} fiado(s) vinculado(s), com saldo de ${money.format(balance)}. Exclua ou quite os fiados individualmente para preservar o histórico financeiro.'),
    actions: [
      TextButton(onPressed: () => Navigator.pop(dialogContext, false), child: Text(canDelete ? 'Cancelar' : 'Fechar')),
      if (canDelete) FilledButton.tonal(
        style: FilledButton.styleFrom(foregroundColor: Colors.red),
        onPressed: () => Navigator.pop(dialogContext, true),
        child: const Text('Excluir cliente'),
      ),
    ],
  ));
  if (ok == true) {
    final deleted = store.deleteCustomer(customer.id);
    if (context.mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(
      content: Text(deleted
        ? 'Cliente excluído. O histórico financeiro foi preservado.'
        : 'Não é possível excluir: este cliente possui fiados vinculados. O histórico foi preservado.'),
    ));
  }
}
'''
s, count = re.subn(r'class CustomersPage extends StatelessWidget \{.*?(?=\nclass DebtsPage extends StatelessWidget \{)', customers_page, s, count=1, flags=re.S)
if count != 1:
    raise SystemExit("Não foi possível atualizar a tela de clientes.")


debts_page = r'''
class DebtsPage extends StatelessWidget {
  const DebtsPage({super.key, required this.store});
  final AppStore store;
  @override
  Widget build(BuildContext context) {
    final debts = [...store.debts]..sort((a, b) => a.due.compareTo(b.due));
    if (debts.isEmpty) return const Center(child: Text('Nenhum fiado lançado.'));
    return ListView(padding: const EdgeInsets.all(12), children: debts.map((d) {
      final color = d.status == 'Vencido'
          ? Colors.red
          : d.status == 'Perto de vencer' ? Colors.orange : Colors.green;
      final purchase = d.purchaseDate == null
          ? ''
          : 'Compra em ${dates.format(d.purchaseDate!)} • ';
      return Card(color: Colors.white, child: ListTile(
        leading: CircleAvatar(
          backgroundColor: color.withOpacity(.12),
          child: Icon(Icons.receipt_long, color: color),
        ),
        title: Text(store.customerName(d.customerId)),
        subtitle: Text('${d.description} • ${purchase}Vence ${dates.format(d.due)}\n${d.status} • Saldo ${money.format(d.balance)}'),
        isThreeLine: true,
        trailing: Row(mainAxisSize: MainAxisSize.min, children: [
          IconButton(
            tooltip: 'Excluir fiado',
            icon: const Icon(Icons.delete_outline, color: Colors.red),
            onPressed: () => _confirmDeleteDebt(context, store, d),
          ),
          PopupMenuButton<String>(
            onSelected: (v) async {
              if (v == 'pay') {
                final amount = await _amountDialog(context, 'Valor recebido', d.balance);
                if (amount != null && amount > 0) store.pay(d, amount);
              } else if (v == 'add') {
                _addDebt(context, store, initialCustomerId: d.customerId);
              } else if (v == 'remind') {
                final matches = store.customers.where((x) => x.id == d.customerId);
                final c = matches.isEmpty ? null : matches.first;
                if (c != null) _whatsAppPreview(context, c, d);
              }
            },
            itemBuilder: (_) => const [
              PopupMenuItem(value: 'add', child: Text('Adicionar fiado para este cliente')),
              PopupMenuItem(value: 'pay', child: Text('Registrar pagamento')),
              PopupMenuItem(value: 'remind', child: Text('Preparar cobrança WhatsApp')),
            ],
          ),
        ]),
      ));
    }).toList());
  }
}

Future<void> _confirmDeleteDebt(BuildContext context, AppStore store, Debt debt) async {
  final ok = await showDialog<bool>(
    context: context,
    builder: (dialogContext) => AlertDialog(
      title: const Text('Excluir fiado?'),
      content: Text(
        'Deseja excluir o fiado de ${store.customerName(debt.customerId)}: ${debt.description}? '
        'Esta ação apagará somente este lançamento e o registro de pagamentos já feitos '
        '(${money.format(debt.paid)}). O cadastro do cliente e os outros fiados serão mantidos. '
        'Não será possível desfazer.',
      ),
      actions: [
        TextButton(
          onPressed: () => Navigator.pop(dialogContext, false),
          child: const Text('Cancelar'),
        ),
        FilledButton.tonal(
          style: FilledButton.styleFrom(foregroundColor: Colors.red),
          onPressed: () => Navigator.pop(dialogContext, true),
          child: const Text('Excluir fiado'),
        ),
      ],
    ),
  );
  if (ok == true) {
    store.deleteDebt(debt.id);
    if (context.mounted) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Fiado excluído. Os outros registros foram mantidos.')),
      );
    }
  }
}
'''
s, debt_count = re.subn(
    r'class DebtsPage extends StatelessWidget \{.*?(?=\nclass ToolsPage extends StatefulWidget \{)',
    lambda match: debts_page,
    s,
    count=1,
    flags=re.S,
)
if debt_count != 1:
    raise SystemExit("Não foi possível inserir a lixeira na tela de fiados.")

add_customer = r'''
Future<void> _addCustomer(BuildContext context, AppStore store) async {
  final name = TextEditingController();
  final phone = TextEditingController();

  Future<void> chooseContact(BuildContext dialogContext, StateSetter setDialogState) async {
    try {
      // READ_CONTACTS é permissão perigosa: declarar no manifest não basta,
      // é preciso pedir em runtime. Sem isso o plugin consulta a agenda sem
      // permissão e o Android encerra o app (SecurityException nativa, que o
      // try/catch do Dart não captura). readonly: só leitura, que é a única
      // permissão declarada no manifest.
      final granted = await FlutterContacts.requestPermission(readonly: true);
      if (!dialogContext.mounted) return;
      if (!granted) {
        ScaffoldMessenger.of(context).showSnackBar(const SnackBar(
          content: Text('Permissão de contatos negada. Para buscar na agenda, permita o acesso aos contatos ou cadastre o cliente manualmente.')));
        return;
      }
      // Abre o seletor nativo do Android/iOS, em vez de tentar listar os contatos
      // dentro do aplicativo. O próprio sistema apresenta a agenda ao usuário.
      final Contact? selected = await FlutterContacts.openExternalPick();
      if (!dialogContext.mounted || selected == null) return;

      // Alguns aparelhos retornam apenas o registro básico; recarrega os campos
      // para garantir nome e telefones antes de preencher o cadastro.
      var contact = selected;
      if (contact.phones.isEmpty) {
        final full = await FlutterContacts.getContact(contact.id, withProperties: true);
        if (!dialogContext.mounted) return;
        if (full != null) contact = full;
      }
      if (contact.phones.isEmpty) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('Esse contato não tem telefone cadastrado. Escolha outro contato.')));
        return;
      }
      setDialogState(() {
        name.text = contact.displayName;
        phone.text = contact.phones.first.number;
      });
    } catch (error) {
      if (context.mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('Não foi possível abrir os contatos do celular: $error')));
      }
    }
  }

  final ok = await showDialog<bool>(context: context, builder: (dialogContext) => StatefulBuilder(builder: (dialogContext, setDialogState) => AlertDialog(
    title: const Text('Novo cliente'),
    content: Column(mainAxisSize: MainAxisSize.min, children: [
      TextField(controller: name, decoration: const InputDecoration(labelText: 'Nome do cliente')),
      TextField(
        controller: phone,
        keyboardType: TextInputType.phone,
        decoration: InputDecoration(
          labelText: 'WhatsApp / telefone',
          suffixIcon: IconButton(
            tooltip: 'Buscar nos contatos',
            onPressed: () => chooseContact(dialogContext, setDialogState),
            icon: const Icon(Icons.contacts_outlined),
          ),
        ),
      ),
      const SizedBox(height: 6),
      Align(alignment: Alignment.centerRight, child: TextButton.icon(
        onPressed: () => chooseContact(dialogContext, setDialogState),
        icon: const Icon(Icons.contact_phone_outlined),
        label: const Text('Buscar nos contatos salvos'),
      )),
    ]),
    actions: [
      TextButton(onPressed: () => Navigator.pop(dialogContext, false), child: const Text('Cancelar')),
      FilledButton(onPressed: () => Navigator.pop(dialogContext, true), child: const Text('Salvar')),
    ],
  )));
  if (ok == true && name.text.trim().isNotEmpty) store.addCustomer(name.text.trim(), phone.text.trim());
  name.dispose();
  phone.dispose();
}
'''
s, count = re.subn(r'Future<void> _addCustomer\(BuildContext context, AppStore store\) async \{.*?(?=\nFuture<void> _addDebt\()', add_customer, s, count=1, flags=re.S)
if count != 1:
    raise SystemExit("Não foi possível atualizar o cadastro de clientes.")

# Add contact selection directly to the New Debt dialog. A selected contact
# is matched by normalized phone; otherwise it is added as a new customer.
debt_dialog = r'''
Future<void> _addDebt(BuildContext context, AppStore store, {String? initialCustomerId}) async {
  if (store.customers.isEmpty) {
    ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Cadastre um cliente primeiro ou escolha um contato.')));
  }
  final description = TextEditingController(text: 'Compra');
  final amount = TextEditingController();
  String? customer = store.customers.any((c) => c.id == initialCustomerId)
      ? initialCustomerId
      : (store.customers.isEmpty ? null : store.customers.first.id);
  final today = DateTime.now();
  DateTime purchaseDate = DateTime(today.year, today.month, today.day);
  DateTime due = DateTime.now().add(const Duration(days: 7));

  Future<void> chooseDebtContact(BuildContext dialogContext, StateSetter setDialog) async {
    try {
      // Ver chooseContact: sem pedir READ_CONTACTS em runtime, o plugin
      // consulta a agenda sem permissão e o Android mata o app.
      final granted = await FlutterContacts.requestPermission(readonly: true);
      if (!dialogContext.mounted) return;
      if (!granted) {
        ScaffoldMessenger.of(context).showSnackBar(const SnackBar(
          content: Text('Permissão de contatos negada. Para buscar na agenda, permita o acesso aos contatos ou cadastre o cliente manualmente.')));
        return;
      }
      final Contact? selected = await FlutterContacts.openExternalPick();
      if (!dialogContext.mounted || selected == null) return;
      var contact = selected;
      if (contact.phones.isEmpty) {
        final full = await FlutterContacts.getContact(contact.id, withProperties: true);
        if (!dialogContext.mounted) return;
        if (full != null) contact = full;
      }
      if (contact.phones.isEmpty) {
        ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Esse contato não tem telefone cadastrado.')));
        return;
      }
      String normalize(String value) => value.replaceAll(RegExp(r'[^0-9]'), '');
      final phone = contact.phones.first.number;
      final normalizedPhone = normalize(phone);
      var existing = store.customers.where((c) =>
        normalizedPhone.isNotEmpty && normalize(c.phone) == normalizedPhone).toList();
      if (existing.isNotEmpty) {
        setDialog(() => customer = existing.first.id);
      } else {
        store.addCustomer(contact.displayName, phone);
        if (store.customers.isNotEmpty) setDialog(() => customer = store.customers.last.id);
      }
    } catch (error) {
      if (context.mounted) ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Não foi possível abrir os contatos: $error')));
    }
  }

  final ok = await showDialog<bool>(context: context, builder: (ctx) => StatefulBuilder(builder: (ctx, set) => AlertDialog(
    title: const Text('Novo fiado'),
    content: SingleChildScrollView(child: Column(mainAxisSize: MainAxisSize.min, children: [
      DropdownButtonFormField<String>(
        value: customer,
        decoration: const InputDecoration(labelText: 'Cliente'),
        items: store.customers.map((c) => DropdownMenuItem(value: c.id, child: Text(c.name))).toList(),
        onChanged: (v) { if (v != null) set(() => customer = v); }),
      Align(alignment: Alignment.centerLeft, child: TextButton.icon(
        onPressed: () => chooseDebtContact(ctx, set),
        icon: const Icon(Icons.contacts_outlined),
        label: const Text('Buscar nos contatos do celular'),
      )),
      TextField(controller: description, decoration: const InputDecoration(labelText: 'Descrição')),
      TextField(controller: amount, keyboardType: const TextInputType.numberWithOptions(decimal: true),
        decoration: const InputDecoration(labelText: 'Valor (R\$)')),
      const SizedBox(height: 10),
      Row(children: [const Text('Data da compra: '), TextButton(onPressed: () async {
        final d = await showDatePicker(context: ctx, initialDate: purchaseDate,
          firstDate: DateTime.now().subtract(const Duration(days: 3650)),
          lastDate: DateTime.now());
        if (d != null) set(() => purchaseDate = d);
      }, child: Text(dates.format(purchaseDate)))]),
      Row(children: [const Text('Vencimento: '), TextButton(onPressed: () async {
        final d = await showDatePicker(context: ctx, initialDate: due,
          firstDate: DateTime.now().subtract(const Duration(days: 365)),
          lastDate: DateTime.now().add(const Duration(days: 3650)));
        if (d != null) set(() => due = d);
      }, child: Text(dates.format(due)))])
    ])),
    actions: [TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancelar')),
      FilledButton(onPressed: customer == null ? null : () => Navigator.pop(ctx, true), child: const Text('Salvar fiado'))])));
  final value = double.tryParse(amount.text.replaceAll(',', '.')) ?? 0;
  if (ok == true && customer != null && value > 0) {
    store.addDebt(customer!, description.text.trim(), value, due, purchaseDate: purchaseDate);
  }
  description.dispose();
  amount.dispose();
}
'''
s, count = re.subn(r'Future<void> _addDebt\(BuildContext context, AppStore store\) async \{.*?(?=\nFuture<double\?> _amountDialog\()', debt_dialog, s, count=1, flags=re.S)
if count != 1: raise SystemExit("Não foi possível atualizar o formulário Novo fiado.")

# Never delete debt history. A customer can be deleted only when no debt
# records are linked; otherwise the user receives a clear explanation.
s = s.replace(
'''  bool deleteCustomer(String customerId) {
    if (debts.any((d) => d.customerId == customerId)) return false;
    customers.removeWhere((c) => c.id == customerId);
    save();
    return true;
  }''',
'''  bool deleteCustomer(String customerId) {
    if (debts.any((d) => d.customerId == customerId)) return false;
    customers.removeWhere((c) => c.id == customerId);
    save();
    return true;
  }''')
s = s.replace(
'''  if (ok == true) {
    store.deleteCustomer(customer.id);
    if (context.mounted) ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Cliente e fiados vinculados excluídos.')));
  }''',
'''  if (ok == true) {
    final deleted = store.deleteCustomer(customer.id);
    if (context.mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(
      content: Text(deleted
        ? 'Cliente excluído. O histórico financeiro foi preservado.'
        : 'Não é possível excluir: este cliente possui fiados vinculados. O histórico foi preservado.'),
    ));
  }''')

main.write_text(s)

pubspec = Path("pubspec.yaml")
p = pubspec.read_text()
if "flutter_contacts:" not in p:
    p = p.replace("  shared_preferences: ^2.2.3", "  shared_preferences: ^2.2.3\n  flutter_contacts: ^1.1.9+2")
pubspec.write_text(p)
print("Tela de clientes e seleção de contatos atualizadas.")


# In-app update checker.
s = s.replace("import 'package:flutter/material.dart';",
"import 'package:flutter/material.dart';\nimport 'dart:convert';\nimport 'package:http/http.dart' as http;\nimport 'package:package_info_plus/package_info_plus.dart';\nimport 'package:url_launcher/url_launcher.dart';")
if "class FiadoUpdateChecker" not in s:
    s += r'''

class FiadoUpdateChecker extends StatefulWidget {
  const FiadoUpdateChecker({super.key, required this.child});
  final Widget child;
  @override
  State<FiadoUpdateChecker> createState() => _FiadoUpdateCheckerState();
}
class _FiadoUpdateCheckerState extends State<FiadoUpdateChecker> {
  String? _downloadUrl;
  String? _latestVersion;
  @override
  void initState() { super.initState(); _checkForUpdate(); }
  Future<void> _checkForUpdate() async {
    try {
      final response = await http.get(Uri.parse('https://raw.githubusercontent.com/ssousaadriano-tech/fiado-facil/main/update.json?t=${DateTime.now().millisecondsSinceEpoch}')).timeout(const Duration(seconds: 12));
      if (response.statusCode != 200) return;
      final data = jsonDecode(response.body) as Map<String, dynamic>;
      final info = await PackageInfo.fromPlatform();
      final latest = (data['version'] ?? '').toString();
      final url = (data['apk_url'] ?? '').toString();
      int compare(String a, String b) {
        final aa = a.split('.').map((v) => int.tryParse(v) ?? 0).toList();
        final bb = b.split('.').map((v) => int.tryParse(v) ?? 0).toList();
        for (var i = 0; i < (aa.length > bb.length ? aa.length : bb.length); i++) {
          final x = i < aa.length ? aa[i] : 0, y = i < bb.length ? bb[i] : 0;
          if (x != y) return x.compareTo(y);
        }
        return 0;
      }
      final latestBuild = int.tryParse((data['build'] ?? '').toString()) ?? 0;
      final currentBuild = int.tryParse(info.buildNumber) ?? 0;
      final versionCompare = compare(latest, info.version);
      if (mounted && latest.isNotEmpty && url.startsWith('https://') && (versionCompare > 0 || (versionCompare == 0 && latestBuild > currentBuild))) {
        setState(() { _latestVersion = latest; _downloadUrl = url; });
      }
    } catch (_) {}
  }
  @override
  Widget build(BuildContext context) => Stack(children: [
    widget.child,
    if (_downloadUrl != null) Positioned(left: 12, right: 12, bottom: 12,
      child: SafeArea(child: Material(elevation: 8, borderRadius: BorderRadius.circular(16),
        color: Theme.of(context).colorScheme.surface,
        child: Padding(padding: const EdgeInsets.all(14),
          child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text('Nova versão disponível', style: Theme.of(context).textTheme.titleMedium),
            const SizedBox(height: 4),
            Text('Fiado Fácil \${_latestVersion} está disponível. Atualize para receber melhorias.'),
            const SizedBox(height: 10),
            Row(children: [
              TextButton(onPressed: () => setState(() => _downloadUrl = null), child: const Text('Depois')),
              const Spacer(),
              FilledButton.icon(onPressed: () async {
                final uri = Uri.tryParse(_downloadUrl!);
                if (uri != null) await launchUrl(uri, mode: LaunchMode.externalApplication);
              }, icon: const Icon(Icons.download), label: const Text('Atualizar agora')),
            ]),
          ]),
        )),
      )),
  ]);
}
'''
    s,n=re.subn(r"MaterialApp\(","MaterialApp(\n      builder: (context, child) => FiadoUpdateChecker(child: child ?? const SizedBox.shrink()),",s,count=1)
    if n!=1: raise SystemExit("MaterialApp não localizado para adicionar a verificação.")
pubspec=Path("pubspec.yaml")
p=pubspec.read_text()
if "  http:" not in p:
    p=p.replace("dependencies:\n","dependencies:\n  http: ^1.2.2\n  package_info_plus: ^8.0.2\n  url_launcher: ^6.3.1\n",1)
p=re.sub(r"(?m)^version:.*$","version: 1.1.0+7",p,count=1)
pubspec.write_text(p)
# Keep the About dialog version in sync with pubspec/update.json.
s=s.replace("applicationVersion: '0.1.0'","applicationVersion: '1.1.0'")
main.write_text(s)


# ---------------------------------------------------------------------------
# Versão 1.1.0 (1.1 + 1.2 do plano de concorrência):
# backup/restaurar, cobrança WhatsApp 1 toque com Pix, alertas de
# vencimento, extrato/recibo compartilhável, busca/ordenação, histórico de
# pagamentos e verificação de atualização robusta com botão manual.
# Tudo entra pelo script de patch, como as melhorias anteriores, e os dados
# já salvos (shared_preferences) continuam compatíveis: campos novos são
# opcionais no JSON.
# ---------------------------------------------------------------------------

# Imports e dependências novas.
_old_import = "import 'package:url_launcher/url_launcher.dart';"
if _old_import not in s:
    raise SystemExit("Import do url_launcher não localizado.")
s = s.replace(_old_import, _old_import + "\nimport 'package:flutter/services.dart';\nimport 'package:share_plus/share_plus.dart';\nimport 'package:file_picker/file_picker.dart';", 1)
pubspec = Path("pubspec.yaml")
p = pubspec.read_text()
if "share_plus:" not in p:
    p = p.replace("dependencies:\n", "dependencies:\n  share_plus: ^11.0.0\n  file_picker: ^10.0.0\n", 1)
pubspec.write_text(p)

# Histórico de pagamentos: cada pagamento vira um registro com data.
# Fiados antigos só têm o total 'paid'; nesses casos 'payments' vem vazio e
# a tela mostra o total já pago sem detalhe, sem quebrar a carga.
_payment_model = r'''
class PaymentRecord {
  PaymentRecord({required this.amount, required this.date});
  final double amount;
  final DateTime date;
  Map<String, dynamic> toJson() => {'amount': amount, 'date': date.toIso8601String()};
  factory PaymentRecord.fromJson(Map<String, dynamic> j) => PaymentRecord(
    amount: (j['amount'] as num?)?.toDouble() ?? 0,
    date: DateTime.tryParse((j['date'] ?? '').toString()) ?? DateTime.now());
}

'''
if "class PaymentRecord" not in s:
    s = s.replace("class Debt {", _payment_model + "class Debt {", 1)
_model_patches_110 = [
    (
        "  DateTime? purchaseDate;",
        "  DateTime? purchaseDate;\n  final List<PaymentRecord> payments = [];",
    ),
    (
        "'purchaseDate': purchaseDate?.toIso8601String()};",
        "'purchaseDate': purchaseDate?.toIso8601String(),\n    'payments': payments.map((p) => p.toJson()).toList()};",
    ),
    (
        "    purchaseDate: j['purchaseDate'] == null ? null : DateTime.tryParse(j['purchaseDate'].toString()));",
        "    purchaseDate: j['purchaseDate'] == null ? null : DateTime.tryParse(j['purchaseDate'].toString()))\n"
        "    ..payments.addAll(((j['payments'] as List?) ?? const [])\n"
        "        .map((x) => PaymentRecord.fromJson(Map<String, dynamic>.from(x as Map))));",
    ),
    (
        "  void pay(Debt debt, double amount) {\n"
        "    debt.paid = (debt.paid + amount).clamp(0, debt.amount).toDouble();\n"
        "    save();\n"
        "  }",
        "  void pay(Debt debt, double amount) {\n"
        "    final before = debt.paid;\n"
        "    debt.paid = (debt.paid + amount).clamp(0, debt.amount).toDouble();\n"
        "    final applied = debt.paid - before;\n"
        "    if (applied > 0) {\n"
        "      debt.payments.add(PaymentRecord(amount: applied, date: DateTime.now()));\n"
        "    }\n"
        "    save();\n"
        "  }",
    ),
]
for _old, _new in _model_patches_110:
    if _old not in s:
        raise SystemExit(f"Trecho do modelo não localizado (1.1.0): {_old[:60]}")
    s = s.replace(_old, _new, 1)

# Configurações da loja (nome + chave Pix) e data do último backup,
# guardadas nas mesmas shared_preferences, sem tocar nos dados existentes.
_store_patches_110 = [
    (
        "  final List<Customer> customers = [];\n  final List<Debt> debts = [];",
        "  final List<Customer> customers = [];\n  final List<Debt> debts = [];\n"
        "  String shopName = '';\n  String pixKey = '';\n  DateTime? lastBackupAt;",
    ),
    (
        "    if (d != null) debts.addAll((jsonDecode(d) as List).map((x) => Debt.fromJson(x)));",
        "    if (d != null) debts.addAll((jsonDecode(d) as List).map((x) => Debt.fromJson(x)));\n"
        "    shopName = prefs!.getString('shopName') ?? '';\n"
        "    pixKey = prefs!.getString('pixKey') ?? '';\n"
        "    final lastBackup = prefs!.getString('lastBackupAt');\n"
        "    lastBackupAt = lastBackup == null ? null : DateTime.tryParse(lastBackup);",
    ),
    (
        "    await prefs?.setString('debts', jsonEncode(debts.map((x) => x.toJson()).toList()));",
        "    await prefs?.setString('debts', jsonEncode(debts.map((x) => x.toJson()).toList()));\n"
        "    await prefs?.setString('shopName', shopName);\n"
        "    await prefs?.setString('pixKey', pixKey);\n"
        "    if (lastBackupAt != null) {\n"
        "      await prefs?.setString('lastBackupAt', lastBackupAt!.toIso8601String());\n"
        "    }",
    ),
]
for _old, _new in _store_patches_110:
    if _old not in s:
        raise SystemExit(f"Trecho da store não localizado (1.1.0): {_old[:60]}")
    s = s.replace(_old, _new, 1)

# Verificação de atualização robusta. A versão anterior só checava uma vez
# na abertura, buscava no raw.githubusercontent (CDN com cache de ~5 min que
# pode ignorar a query anti-cache) e engolia qualquer erro em silêncio — por
# isso o aviso podia não aparecer logo após uma publicação. Agora: fonte
# principal é a API do GitHub (sem esse cache), com fallback para o raw,
# reverificação ao voltar para o app e botão manual com retorno sempre
# visível (nova versão, já atualizado ou erro de conexão).
_update_checker = r'''
const String _appVersionLabel = '1.1.0';

Future<Map<String, dynamic>?> _fetchUpdateInfo() async {
  final stamp = DateTime.now().millisecondsSinceEpoch;
  final sources = <Map<String, String>>[
    {
      'url': 'https://api.github.com/repos/ssousaadriano-tech/fiado-facil/contents/update.json?ref=main&t=$stamp',
      'accept': 'application/vnd.github.raw+json',
    },
    {
      'url': 'https://raw.githubusercontent.com/ssousaadriano-tech/fiado-facil/main/update.json?t=$stamp',
      'accept': 'application/json',
    },
  ];
  for (final source in sources) {
    try {
      final response = await http.get(Uri.parse(source['url']!), headers: {
        'Accept': source['accept']!,
        'Cache-Control': 'no-cache',
      }).timeout(const Duration(seconds: 12));
      if (response.statusCode != 200) continue;
      final data = jsonDecode(response.body);
      if (data is Map<String, dynamic> && (data['version'] ?? '').toString().isNotEmpty) {
        return data;
      }
    } catch (_) {
      // Tenta a próxima fonte; quem chama decide como avisar o usuário.
    }
  }
  return null;
}

bool _isNewerVersion(String latest, int latestBuild, String current, int currentBuild) {
  int compare(String a, String b) {
    final aa = a.split('.').map((v) => int.tryParse(v) ?? 0).toList();
    final bb = b.split('.').map((v) => int.tryParse(v) ?? 0).toList();
    final length = aa.length > bb.length ? aa.length : bb.length;
    for (var i = 0; i < length; i++) {
      final x = i < aa.length ? aa[i] : 0;
      final y = i < bb.length ? bb[i] : 0;
      if (x != y) return x.compareTo(y);
    }
    return 0;
  }
  final versionCompare = compare(latest, current);
  return versionCompare > 0 || (versionCompare == 0 && latestBuild > currentBuild);
}

Future<void> _openUpdateDownload(BuildContext context, String url) async {
  final uri = Uri.tryParse(url);
  var opened = false;
  if (uri != null) {
    try {
      opened = await launchUrl(uri, mode: LaunchMode.externalApplication);
    } catch (_) {
      opened = false;
    }
  }
  if (!opened && context.mounted) {
    ScaffoldMessenger.of(context).showSnackBar(const SnackBar(
      content: Text('Não foi possível abrir o download. Verifique sua conexão e tente de novo.')));
  }
}

/// Botão manual "Verificar atualização": sempre mostra um resultado.
Future<void> _manualUpdateCheck(BuildContext context) async {
  showDialog<void>(
    context: context,
    barrierDismissible: false,
    builder: (_) => const AlertDialog(
      content: Row(children: [
        CircularProgressIndicator(),
        SizedBox(width: 16),
        Expanded(child: Text('Verificando atualização...')),
      ]),
    ),
  );
  final data = await _fetchUpdateInfo();
  final info = await PackageInfo.fromPlatform();
  if (!context.mounted) return;
  Navigator.of(context, rootNavigator: true).pop();
  if (data == null) {
    await showDialog<void>(context: context, builder: (_) => AlertDialog(
      title: const Text('Não foi possível verificar'),
      content: const Text('Sem conexão com o servidor de atualizações no momento. '
          'Confira sua internet e tente de novo.'),
      actions: [TextButton(onPressed: () => Navigator.pop(context), child: const Text('Fechar'))],
    ));
    return;
  }
  final latest = (data['version'] ?? '').toString();
  final latestBuild = int.tryParse((data['build'] ?? '').toString()) ?? 0;
  final currentBuild = int.tryParse(info.buildNumber) ?? 0;
  final url = (data['apk_url'] ?? '').toString();
  if (_isNewerVersion(latest, latestBuild, info.version, currentBuild) && url.startsWith('https://')) {
    await showDialog<void>(context: context, builder: (dialogContext) => AlertDialog(
      title: const Text('Nova versão disponível'),
      content: Text('Fiado Fácil $latest está disponível (você está na ${info.version}). '
          'Atualize para receber as melhorias. Seus dados são preservados.'),
      actions: [
        TextButton(onPressed: () => Navigator.pop(dialogContext), child: const Text('Depois')),
        FilledButton.icon(
          onPressed: () { Navigator.pop(dialogContext); _openUpdateDownload(context, url); },
          icon: const Icon(Icons.download),
          label: const Text('Atualizar agora'),
        ),
      ],
    ));
  } else {
    await showDialog<void>(context: context, builder: (_) => AlertDialog(
      title: const Text('Você já está atualizado'),
      content: Text('O Fiado Fácil ${info.version} é a versão mais recente.'),
      actions: [TextButton(onPressed: () => Navigator.pop(context), child: const Text('Fechar'))],
    ));
  }
}

class FiadoUpdateChecker extends StatefulWidget {
  const FiadoUpdateChecker({super.key, required this.child});
  final Widget child;
  @override
  State<FiadoUpdateChecker> createState() => _FiadoUpdateCheckerState();
}

class _FiadoUpdateCheckerState extends State<FiadoUpdateChecker> with WidgetsBindingObserver {
  String? _downloadUrl;
  String? _latestVersion;
  bool _dismissed = false;
  DateTime? _lastCheck;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _checkForUpdate();
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    // Ao voltar para o app, reverifica se a última checagem foi há mais de
    // 10 minutos (ex.: ele publicou a versão e reabriu o app em seguida).
    if (state == AppLifecycleState.resumed &&
        (_lastCheck == null || DateTime.now().difference(_lastCheck!).inMinutes >= 10)) {
      _checkForUpdate();
    }
  }

  Future<void> _checkForUpdate() async {
    _lastCheck = DateTime.now();
    final data = await _fetchUpdateInfo();
    if (data == null || !mounted) return;
    final info = await PackageInfo.fromPlatform();
    final latest = (data['version'] ?? '').toString();
    final latestBuild = int.tryParse((data['build'] ?? '').toString()) ?? 0;
    final currentBuild = int.tryParse(info.buildNumber) ?? 0;
    final url = (data['apk_url'] ?? '').toString();
    if (mounted && url.startsWith('https://') &&
        _isNewerVersion(latest, latestBuild, info.version, currentBuild)) {
      setState(() { _latestVersion = latest; _downloadUrl = url; _dismissed = false; });
    }
  }

  @override
  Widget build(BuildContext context) => Stack(children: [
    widget.child,
    if (_downloadUrl != null && !_dismissed)
      Positioned(left: 12, right: 12, bottom: 92,
        child: SafeArea(child: Material(elevation: 8, borderRadius: BorderRadius.circular(16),
          color: Theme.of(context).colorScheme.surface,
          child: Padding(padding: const EdgeInsets.all(14),
            child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text('Nova versão disponível', style: Theme.of(context).textTheme.titleMedium),
              const SizedBox(height: 4),
              Text('Fiado Fácil $_latestVersion está disponível. Atualize para receber as melhorias. Seus dados são preservados.'),
              const SizedBox(height: 10),
              Row(children: [
                TextButton(onPressed: () => setState(() => _dismissed = true), child: const Text('Depois')),
                const Spacer(),
                FilledButton.icon(
                  onPressed: () => _openUpdateDownload(context, _downloadUrl!),
                  icon: const Icon(Icons.download),
                  label: const Text('Atualizar agora')),
              ]),
            ]),
          )))),
  ]);
}
'''
s, _checker_count = re.subn(
    r'\nclass FiadoUpdateChecker extends StatefulWidget \{.*\Z',
    lambda match: "\n" + _update_checker,
    s,
    count=1,
    flags=re.S,
)
if _checker_count != 1:
    raise SystemExit("Não foi possível substituir o verificador de atualização.")

# Ajudantes compartilhados: telefone/WhatsApp, mensagens, extrato, recibo,
# backup e tela de detalhe do cliente. Acrescentados ao fim do main.dart.
_helpers_110 = r'''

DateTime _dateOnly(DateTime d) => DateTime(d.year, d.month, d.day);

double _customerBalance(AppStore store, String customerId) =>
    store.debts.where((d) => d.customerId == customerId).fold(0.0, (s, d) => s + d.balance);

List<Debt> _openDebtsOf(AppStore store, String customerId) =>
    store.debts.where((d) => d.customerId == customerId && d.balance > 0).toList()
      ..sort((a, b) => a.due.compareTo(b.due));

/// Normaliza telefone brasileiro para o formato do wa.me (55 + DDD + número).
/// Retorna null se não parecer um telefone válido.
String? _normalizePhone(String raw) {
  var digits = raw.replaceAll(RegExp(r'[^0-9]'), '');
  if (digits.startsWith('0')) digits = digits.substring(1);
  if (digits.length == 10 || digits.length == 11) digits = '55$digits';
  if ((digits.length == 12 || digits.length == 13) && digits.startsWith('55')) return digits;
  return null;
}

String _chargeMessage(AppStore store, Customer customer, {Debt? debt}) {
  final open = _openDebtsOf(store, customer.id);
  final total = debt?.balance ?? open.fold<double>(0.0, (s, d) => s + d.balance);
  final due = debt?.due ?? (open.isEmpty ? null : open.first.due);
  final buffer = StringBuffer()
    ..writeln('Olá, ${customer.name}! Tudo bem?')
    ..writeln('Passando para lembrar do seu saldo em aberto'
        '${store.shopName.trim().isEmpty ? '' : ' aqui na ${store.shopName.trim()}'}: '
        '*${money.format(total)}*${due == null ? '' : ', com vencimento em ${dates.format(due)}'}.');
  if (debt != null) {
    buffer.writeln('Referente a: ${debt.description}'
        '${debt.purchaseDate == null ? '' : ' (compra em ${dates.format(debt.purchaseDate!)})'}.');
  } else if (open.length > 1) {
    buffer.writeln('São ${open.length} compras em aberto.');
  }
  if (store.pixKey.trim().isNotEmpty) {
    buffer
      ..writeln('Se puder pagar pelo Pix, a chave é:')
      ..writeln(store.pixKey.trim());
  }
  buffer.writeln('Se já tiver pago, por favor desconsidere. Obrigado!');
  return buffer.toString().trim();
}

String _statementText(AppStore store, Customer customer) {
  final debts = store.debts.where((d) => d.customerId == customer.id).toList()
    ..sort((a, b) => (a.purchaseDate ?? a.due).compareTo(b.purchaseDate ?? b.due));
  final buffer = StringBuffer()
    ..writeln('*Extrato de fiado${store.shopName.trim().isEmpty ? '' : ' — ${store.shopName.trim()}'}*')
    ..writeln('Cliente: ${customer.name}')
    ..writeln('Emitido em ${dates.format(DateTime.now())}')
    ..writeln('------------------------------');
  if (debts.isEmpty) {
    buffer.writeln('Nenhuma compra lançada.');
  }
  for (final d in debts) {
    buffer.writeln('${d.purchaseDate == null ? '' : '${dates.format(d.purchaseDate!)} • '}'
        '${d.description}: ${money.format(d.amount)} '
        '(vence ${dates.format(d.due)} • ${d.status.toLowerCase()})');
    final recorded = d.payments.fold(0.0, (s, p) => s + p.amount);
    if (d.paid - recorded > 0.005) {
      buffer.writeln('  Pagamentos anteriores: ${money.format(d.paid - recorded)}');
    }
    for (final p in d.payments) {
      buffer.writeln('  Pagamento em ${dates.format(p.date)}: ${money.format(p.amount)}');
    }
    if (d.balance > 0) buffer.writeln('  Saldo desta compra: ${money.format(d.balance)}');
  }
  buffer
    ..writeln('------------------------------')
    ..writeln('*Saldo total em aberto: ${money.format(_customerBalance(store, customer.id))}*');
  if (store.pixKey.trim().isNotEmpty) {
    buffer.writeln('Chave Pix para pagamento: ${store.pixKey.trim()}');
  }
  return buffer.toString().trim();
}

String _receiptText(AppStore store, Customer customer, Debt debt, double amount) {
  final buffer = StringBuffer()
    ..writeln('*Recibo de pagamento${store.shopName.trim().isEmpty ? '' : ' — ${store.shopName.trim()}'}*')
    ..writeln('Recebemos de ${customer.name} o valor de *${money.format(amount)}* '
        'em ${dates.format(DateTime.now())}, referente a: ${debt.description}.')
    ..writeln(debt.balance > 0
        ? 'Saldo restante desta compra: ${money.format(debt.balance)} (vence ${dates.format(debt.due)}).'
        : 'Esta compra está quitada.')
    ..writeln('Saldo total em aberto: ${money.format(_customerBalance(store, customer.id))}.')
    ..writeln('Obrigado!');
  return buffer.toString().trim();
}

Future<void> _openWhatsApp(BuildContext context, String phone, String message) async {
  final normalized = _normalizePhone(phone);
  if (normalized == null) {
    await _shareTextDialog(context, 'Mensagem', message, phone: phone);
    return;
  }
  final uri = Uri.parse('https://wa.me/$normalized?text=${Uri.encodeComponent(message)}');
  var opened = false;
  try {
    opened = await launchUrl(uri, mode: LaunchMode.externalApplication);
  } catch (_) {
    opened = false;
  }
  if (!opened && context.mounted) {
    await _shareTextDialog(context, 'Mensagem', message, phone: phone);
  }
}

/// Mostra um texto (cobrança, extrato ou recibo) com opções de enviar pelo
/// WhatsApp do cliente, compartilhar em outro app ou copiar.
Future<void> _shareTextDialog(BuildContext context, String title, String text, {String? phone}) async {
  final validPhone = (phone != null && _normalizePhone(phone) != null) ? phone : null;
  await showDialog<void>(context: context, builder: (dialogContext) => AlertDialog(
    title: Text(title),
    content: SingleChildScrollView(child: SelectableText(text)),
    actions: [
      TextButton(onPressed: () => Navigator.pop(dialogContext), child: const Text('Fechar')),
      TextButton.icon(
        onPressed: () async {
          await Clipboard.setData(ClipboardData(text: text));
          if (dialogContext.mounted) Navigator.pop(dialogContext);
          if (context.mounted) {
            ScaffoldMessenger.of(context).showSnackBar(
              const SnackBar(content: Text('Mensagem copiada.')));
          }
        },
        icon: const Icon(Icons.copy),
        label: const Text('Copiar'),
      ),
      TextButton.icon(
        onPressed: () async {
          Navigator.pop(dialogContext);
          await SharePlus.instance.share(ShareParams(text: text));
        },
        icon: const Icon(Icons.share),
        label: const Text('Compartilhar'),
      ),
      if (validPhone != null)
        FilledButton.icon(
          onPressed: () {
            Navigator.pop(dialogContext);
            _openWhatsApp(context, validPhone, text);
          },
          icon: const Icon(Icons.chat),
          label: const Text('WhatsApp'),
        ),
    ],
  ));
}

Future<void> _chargeCustomer(BuildContext context, AppStore store, Customer customer, {Debt? debt}) async {
  final message = _chargeMessage(store, customer, debt: debt);
  if (_normalizePhone(customer.phone) == null) {
    if (context.mounted) {
      ScaffoldMessenger.of(context).showSnackBar(const SnackBar(
        content: Text('Este cliente não tem WhatsApp válido cadastrado. Você pode copiar a mensagem.')));
    }
    await _shareTextDialog(context, 'Cobrança para ${customer.name}', message);
    return;
  }
  await _openWhatsApp(context, customer.phone, message);
}

Future<void> _registerPayment(BuildContext context, AppStore store, Debt debt) async {
  final amount = await _amountDialog(context, 'Valor recebido', debt.balance);
  if (amount == null || amount <= 0 || !context.mounted) return;
  final before = debt.paid;
  store.pay(debt, amount);
  final applied = debt.paid - before;
  if (applied <= 0 || !context.mounted) return;
  final matches = store.customers.where((c) => c.id == debt.customerId);
  final customer = matches.isEmpty ? null : matches.first;
  if (customer == null) return;
  final receipt = _receiptText(store, customer, debt, applied);
  await showDialog<void>(context: context, builder: (dialogContext) => AlertDialog(
    title: const Text('Pagamento registrado'),
    content: SingleChildScrollView(child: SelectableText(receipt)),
    actions: [
      TextButton(onPressed: () => Navigator.pop(dialogContext), child: const Text('Fechar')),
      TextButton.icon(
        onPressed: () async {
          Navigator.pop(dialogContext);
          await SharePlus.instance.share(ShareParams(text: receipt));
        },
        icon: const Icon(Icons.share),
        label: const Text('Compartilhar recibo'),
      ),
      if (_normalizePhone(customer.phone) != null)
        FilledButton.icon(
          onPressed: () {
            Navigator.pop(dialogContext);
            _openWhatsApp(context, customer.phone, receipt);
          },
          icon: const Icon(Icons.chat),
          label: const Text('Enviar no WhatsApp'),
        ),
    ],
  ));
}

String _backupJson(AppStore store) => const JsonEncoder.withIndent('  ').convert({
  'app': 'fiado_facil',
  'backupVersion': 1,
  'exportedAt': DateTime.now().toIso8601String(),
  'shopName': store.shopName,
  'pixKey': store.pixKey,
  'customers': store.customers.map((c) => c.toJson()).toList(),
  'debts': store.debts.map((d) => d.toJson()).toList(),
});

/// Valida e restaura um backup. Só substitui os dados depois de conferir o
/// arquivo inteiro; se algo estiver errado, lança FormatException e nada muda.
({int customers, int debts}) _restoreBackup(AppStore store, String content) {
  final decoded = jsonDecode(content);
  if (decoded is! Map<String, dynamic>) {
    throw const FormatException('O arquivo não é um backup do Fiado Fácil.');
  }
  final rawCustomers = decoded['customers'];
  final rawDebts = decoded['debts'];
  if (rawCustomers is! List || rawDebts is! List) {
    throw const FormatException('O arquivo não contém clientes e fiados.');
  }
  final customers = rawCustomers
      .map((x) => Customer.fromJson(Map<String, dynamic>.from(x as Map)))
      .toList();
  final debts = rawDebts
      .map((x) => Debt.fromJson(Map<String, dynamic>.from(x as Map)))
      .toList();
  store.customers
    ..clear()
    ..addAll(customers);
  store.debts
    ..clear()
    ..addAll(debts);
  store.shopName = (decoded['shopName'] ?? '').toString();
  store.pixKey = (decoded['pixKey'] ?? '').toString();
  store.save();
  return (customers: customers.length, debts: debts.length);
}

Future<void> _exportBackup(BuildContext context, AppStore store) async {
  final now = DateTime.now();
  final stamp = '${now.year}${now.month.toString().padLeft(2, '0')}${now.day.toString().padLeft(2, '0')}';
  final bytes = utf8.encode(_backupJson(store));
  final result = await SharePlus.instance.share(ShareParams(
    files: [XFile.fromData(bytes, name: 'fiado-facil-backup-$stamp.json', mimeType: 'application/json')],
    fileNameOverrides: ['fiado-facil-backup-$stamp.json'],
    text: 'Backup do Fiado Fácil de ${dates.format(now)}. Guarde este arquivo em local seguro.',
  ));
  if (result.status != ShareResultStatus.dismissed) {
    store.lastBackupAt = now;
    await store.save();
    if (context.mounted) {
      ScaffoldMessenger.of(context).showSnackBar(const SnackBar(
        content: Text('Backup gerado. Guarde o arquivo em local seguro (Drive, e-mail, WhatsApp para você mesmo).')));
    }
  }
}

Future<void> _importBackup(BuildContext context, AppStore store) async {
  final picked = await FilePicker.platform.pickFiles(
    type: FileType.custom,
    allowedExtensions: ['json'],
    withData: true,
  );
  if (picked == null || picked.files.isEmpty || !context.mounted) return;
  final bytes = picked.files.first.bytes;
  if (bytes == null) {
    ScaffoldMessenger.of(context).showSnackBar(const SnackBar(
      content: Text('Não foi possível ler o arquivo escolhido.')));
    return;
  }
  String content;
  int customersCount;
  int debtsCount;
  try {
    content = utf8.decode(bytes);
    final decoded = jsonDecode(content);
    if (decoded is! Map<String, dynamic> ||
        decoded['customers'] is! List || decoded['debts'] is! List) {
      throw const FormatException('Arquivo inválido.');
    }
    customersCount = (decoded['customers'] as List).length;
    debtsCount = (decoded['debts'] as List).length;
  } catch (_) {
    if (context.mounted) {
      ScaffoldMessenger.of(context).showSnackBar(const SnackBar(
        content: Text('Esse arquivo não é um backup válido do Fiado Fácil. Nada foi alterado.')));
    }
    return;
  }
  final confirmed = await showDialog<bool>(context: context, builder: (dialogContext) => AlertDialog(
    title: const Text('Restaurar backup?'),
    content: Text('O backup tem $customersCount cliente(s) e $debtsCount fiado(s).\n\n'
        'Restaurar SUBSTITUI todos os dados atuais do app pelos do arquivo. '
        'Se tiver dados novos que não estão no backup, eles serão perdidos. '
        'Na dúvida, exporte um backup dos dados atuais antes.'),
    actions: [
      TextButton(onPressed: () => Navigator.pop(dialogContext, false), child: const Text('Cancelar')),
      FilledButton(
        onPressed: () => Navigator.pop(dialogContext, true),
        child: const Text('Substituir e restaurar'),
      ),
    ],
  ));
  if (confirmed != true || !context.mounted) return;
  try {
    final summary = _restoreBackup(store, content);
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(
      content: Text('Backup restaurado: ${summary.customers} cliente(s) e ${summary.debts} fiado(s).')));
  } catch (_) {
    ScaffoldMessenger.of(context).showSnackBar(const SnackBar(
      content: Text('Não foi possível restaurar esse arquivo. Nada foi alterado.')));
  }
}

void _openCustomerDetail(BuildContext context, AppStore store, Customer customer) {
  Navigator.of(context).push(MaterialPageRoute(
    builder: (_) => CustomerDetailPage(store: store, customerId: customer.id),
  ));
}

class CustomerDetailPage extends StatelessWidget {
  const CustomerDetailPage({super.key, required this.store, required this.customerId});
  final AppStore store;
  final String customerId;

  @override
  Widget build(BuildContext context) => AnimatedBuilder(
    animation: store,
    builder: (context, _) {
      final matches = store.customers.where((c) => c.id == customerId);
      if (matches.isEmpty) {
        return Scaffold(
          appBar: AppBar(title: const Text('Cliente')),
          body: const Center(child: Text('Cliente não encontrado.')),
        );
      }
      final customer = matches.first;
      final debts = store.debts.where((d) => d.customerId == customer.id).toList()
        ..sort((a, b) => b.due.compareTo(a.due));
      final balance = _customerBalance(store, customer.id);
      return Scaffold(
        appBar: AppBar(title: Text(customer.name)),
        body: ListView(padding: const EdgeInsets.all(16), children: [
          Text(customer.phone.isEmpty ? 'Sem WhatsApp cadastrado' : customer.phone,
              style: const TextStyle(color: Colors.black54)),
          const SizedBox(height: 8),
          Text('Saldo em aberto: ${money.format(balance)}',
              style: const TextStyle(fontSize: 22, fontWeight: FontWeight.bold)),
          const SizedBox(height: 14),
          Wrap(spacing: 8, runSpacing: 8, children: [
            FilledButton.icon(
              onPressed: balance > 0 ? () => _chargeCustomer(context, store, customer) : null,
              icon: const Icon(Icons.chat),
              label: const Text('Cobrar no WhatsApp'),
            ),
            OutlinedButton.icon(
              onPressed: () => _shareTextDialog(
                  context, 'Extrato de ${customer.name}', _statementText(store, customer),
                  phone: customer.phone),
              icon: const Icon(Icons.receipt_long),
              label: const Text('Extrato'),
            ),
            OutlinedButton.icon(
              onPressed: () => _addDebt(context, store, initialCustomerId: customer.id),
              icon: const Icon(Icons.add_card),
              label: const Text('Adicionar fiado'),
            ),
          ]),
          const SizedBox(height: 20),
          const Text('Compras e pagamentos', style: TextStyle(fontSize: 17, fontWeight: FontWeight.bold)),
          const SizedBox(height: 8),
          if (debts.isEmpty) const Text('Nenhum fiado lançado para este cliente.'),
          ...debts.map((d) {
            final recorded = d.payments.fold(0.0, (s, p) => s + p.amount);
            return Card(color: Colors.white, child: Padding(
              padding: const EdgeInsets.all(12),
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Row(children: [
                  Expanded(child: Text(d.description,
                      style: const TextStyle(fontWeight: FontWeight.w600))),
                  Text(money.format(d.amount),
                      style: const TextStyle(fontWeight: FontWeight.w600)),
                ]),
                Text('${d.purchaseDate == null ? '' : 'Compra em ${dates.format(d.purchaseDate!)} • '}'
                    'Vence ${dates.format(d.due)} • ${d.status}'
                    '${d.balance > 0 ? ' • Saldo ${money.format(d.balance)}' : ''}',
                    style: const TextStyle(color: Colors.black54, fontSize: 13)),
                if (d.paid - recorded > 0.005)
                  Text('Pagamentos anteriores: ${money.format(d.paid - recorded)}',
                      style: const TextStyle(color: Colors.black54, fontSize: 13)),
                ...d.payments.map((p) => Text(
                    'Pagamento em ${dates.format(p.date)}: ${money.format(p.amount)}',
                    style: const TextStyle(color: Colors.black54, fontSize: 13))),
                if (d.balance > 0)
                  Align(alignment: Alignment.centerRight, child: TextButton.icon(
                    onPressed: () => _registerPayment(context, store, d),
                    icon: const Icon(Icons.payments_outlined),
                    label: const Text('Registrar pagamento'),
                  )),
              ]),
            ));
          }),
        ]),
      );
    },
  );
}
'''
s += _helpers_110

# Início com alertas "Vence hoje" e "Atrasados" e lembrete de backup.
_dashboard_page = r'''
class DashboardPage extends StatelessWidget {
  const DashboardPage({super.key, required this.store, required this.onNavigate});
  final AppStore store;
  final ValueChanged<int> onNavigate;

  Widget _alertSection(BuildContext context, String title, List<Debt> debts, Color color, IconData icon) {
    if (debts.isEmpty) return const SizedBox.shrink();
    final total = debts.fold(0.0, (s, d) => s + d.balance);
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      const SizedBox(height: 18),
      Row(children: [
        Icon(icon, color: color),
        const SizedBox(width: 8),
        Expanded(child: Text('$title (${debts.length})',
            style: const TextStyle(fontSize: 17, fontWeight: FontWeight.bold))),
        Text(money.format(total), style: TextStyle(fontWeight: FontWeight.bold, color: color)),
      ]),
      const SizedBox(height: 8),
      ...debts.map((d) {
        final matches = store.customers.where((c) => c.id == d.customerId);
        final customer = matches.isEmpty ? null : matches.first;
        return Card(color: Colors.white, child: ListTile(
          leading: CircleAvatar(backgroundColor: color.withOpacity(.12), child: Icon(Icons.receipt_long, color: color)),
          title: Text(store.customerName(d.customerId)),
          subtitle: Text('${d.description} • Vence ${dates.format(d.due)} • Saldo ${money.format(d.balance)}'),
          trailing: customer == null ? null : IconButton(
            tooltip: 'Cobrar no WhatsApp',
            icon: const Icon(Icons.chat, color: Color(0xFF138442)),
            onPressed: () => _chargeCustomer(context, store, customer, debt: d),
          ),
          onTap: customer == null ? null : () => _openCustomerDetail(context, store, customer),
        ));
      }),
    ]);
  }

  @override
  Widget build(BuildContext context) {
    final today = _dateOnly(DateTime.now());
    final open = store.debts.where((d) => d.balance > 0).toList();
    final dueToday = open.where((d) => _dateOnly(d.due) == today).toList()
      ..sort((a, b) => a.due.compareTo(b.due));
    final overdue = open.where((d) => _dateOnly(d.due).isBefore(today)).toList()
      ..sort((a, b) => a.due.compareTo(b.due));
    final needsBackup = store.lastBackupAt == null ||
        DateTime.now().difference(store.lastBackupAt!).inDays >= 7;
    return ListView(padding: const EdgeInsets.all(16), children: [
      Container(padding: const EdgeInsets.all(20), decoration: BoxDecoration(
        gradient: const LinearGradient(colors: [Color(0xFF087B39), Color(0xFF20B85A)]),
        borderRadius: BorderRadius.circular(22)),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          const Text('CONTAS A RECEBER', style: TextStyle(color: Colors.white70, letterSpacing: 1)),
          const SizedBox(height: 8),
          Text(money.format(store.totalReceivable), style: const TextStyle(color: Colors.white, fontSize: 32, fontWeight: FontWeight.bold)),
          const SizedBox(height: 14),
          Text('${store.debts.length} lançamentos • ${store.customers.length} clientes',
            style: const TextStyle(color: Colors.white)),
        ])),
      if (needsBackup) ...[
        const SizedBox(height: 12),
        Card(color: const Color(0xFFFFF4E0), child: ListTile(
          leading: const Icon(Icons.backup_outlined, color: Colors.orange),
          title: Text(store.lastBackupAt == null
              ? 'Você ainda não fez backup'
              : 'Último backup em ${dates.format(store.lastBackupAt!)}'),
          subtitle: const Text('Faça backup para não perder seus fiados se trocar ou perder o celular.'),
          trailing: const Icon(Icons.chevron_right),
          onTap: () => onNavigate(3),
        )),
      ],
      _alertSection(context, 'Vence hoje', dueToday, Colors.orange, Icons.event_available),
      _alertSection(context, 'Atrasados', overdue, Colors.red, Icons.warning_amber),
      const SizedBox(height: 16),
      Row(children: [
        Expanded(child: _metric('Vencidos', store.overdue, Colors.red, Icons.warning_amber)),
        const SizedBox(width: 10),
        Expanded(child: _metric('Perto de vencer', store.nearDue, Colors.orange, Icons.event)),
      ]),
      const SizedBox(height: 10),
      Row(children: [
        Expanded(child: _metric('Já recebido', store.received, Colors.green, Icons.check_circle_outline)),
        const SizedBox(width: 10),
        Expanded(child: _metric('Clientes', store.customers.length.toDouble(), Colors.blue, Icons.people_outline, numeric: false)),
      ]),
      const SizedBox(height: 22),
      const Text('Acesso rápido', style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold)),
      const SizedBox(height: 10),
      _actionTile(context, Icons.person_add_alt, 'Cadastrar cliente', 'Adicione um cliente e seu WhatsApp', () => onNavigate(1)),
      _actionTile(context, Icons.add_card, 'Lançar novo fiado', 'Registre uma venda e vencimento', () => onNavigate(2)),
      _actionTile(context, Icons.backup_outlined, 'Backup e configurações', 'Chave Pix, backup e atualização', () => onNavigate(3)),
    ]);
  }
}

'''
s, _dash_count = re.subn(
    r'class DashboardPage extends StatelessWidget \{.*?(?=\nWidget _metric\()',
    lambda match: _dashboard_page,
    s,
    count=1,
    flags=re.S,
)
if _dash_count != 1:
    raise SystemExit("Não foi possível atualizar a tela inicial.")

# Clientes com busca e ordenação; toque abre o detalhe (cobrar, extrato,
# histórico). Mantém atalhos de adicionar fiado e excluir.
_customers_page = r'''
class CustomersPage extends StatefulWidget {
  const CustomersPage({super.key, required this.store});
  final AppStore store;
  @override
  State<CustomersPage> createState() => _CustomersPageState();
}

class _CustomersPageState extends State<CustomersPage> {
  final _search = TextEditingController();
  String _sort = 'nome';

  @override
  void dispose() {
    _search.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final store = widget.store;
    final query = _search.text.trim().toLowerCase();
    final customers = store.customers
        .where((c) => query.isEmpty ||
            c.name.toLowerCase().contains(query) || c.phone.contains(query))
        .toList();
    if (_sort == 'saldo') {
      customers.sort((a, b) =>
          _customerBalance(store, b.id).compareTo(_customerBalance(store, a.id)));
    } else {
      customers.sort((a, b) => a.name.toLowerCase().compareTo(b.name.toLowerCase()));
    }
    return Column(children: [
      Padding(padding: const EdgeInsets.fromLTRB(12, 12, 12, 4), child: Row(children: [
        Expanded(child: TextField(
          controller: _search,
          onChanged: (_) => setState(() {}),
          decoration: InputDecoration(
            hintText: 'Buscar cliente por nome ou telefone',
            prefixIcon: const Icon(Icons.search),
            filled: true,
            fillColor: Colors.white,
            border: OutlineInputBorder(borderRadius: BorderRadius.circular(12)),
          ),
        )),
        const SizedBox(width: 8),
        DropdownButton<String>(
          value: _sort,
          items: const [
            DropdownMenuItem(value: 'nome', child: Text('Nome')),
            DropdownMenuItem(value: 'saldo', child: Text('Maior saldo')),
          ],
          onChanged: (v) { if (v != null) setState(() => _sort = v); },
        ),
      ])),
      Expanded(child: customers.isEmpty
        ? Center(child: Text(store.customers.isEmpty
            ? 'Nenhum cliente cadastrado. Toque em Cliente para começar.'
            : 'Nenhum cliente encontrado para essa busca.'))
        : ListView(padding: const EdgeInsets.all(12), children: customers.map((c) {
          final balance = _customerBalance(store, c.id);
          return Card(color: Colors.white, child: ListTile(
            leading: const CircleAvatar(child: Icon(Icons.person)),
            title: Text(c.name),
            subtitle: Text('${c.phone.isEmpty ? "Sem WhatsApp cadastrado" : c.phone}\nSaldo em aberto: ${money.format(balance)}'),
            isThreeLine: true,
            trailing: Row(mainAxisSize: MainAxisSize.min, children: [
              IconButton(
                tooltip: 'Cobrar no WhatsApp',
                icon: const Icon(Icons.chat, color: Color(0xFF138442)),
                onPressed: balance > 0 ? () => _chargeCustomer(context, store, c) : null,
              ),
              IconButton(
                tooltip: 'Adicionar fiado',
                icon: const Icon(Icons.add_card, color: Color(0xFF138442)),
                onPressed: () => _addDebt(context, store, initialCustomerId: c.id),
              ),
              IconButton(
                tooltip: 'Excluir cliente',
                icon: const Icon(Icons.delete_forever_outlined, color: Colors.red),
                onPressed: () => _confirmDeleteCustomer(context, store, c, balance),
              ),
            ]),
            onTap: () => _openCustomerDetail(context, store, c),
          ));
        }).toList())),
    ]);
  }
}

'''
s, _customers_count = re.subn(
    r'class CustomersPage extends StatelessWidget \{.*?(?=\nFuture<void> _confirmDeleteCustomer\()',
    lambda match: _customers_page,
    s,
    count=1,
    flags=re.S,
)
if _customers_count != 1:
    raise SystemExit("Não foi possível atualizar a tela de clientes (busca).")

# Fiados com busca e ordenação; cobrança vira WhatsApp 1 toque com Pix e o
# pagamento gera recibo compartilhável.
_debts_page = r'''
class DebtsPage extends StatefulWidget {
  const DebtsPage({super.key, required this.store});
  final AppStore store;
  @override
  State<DebtsPage> createState() => _DebtsPageState();
}

class _DebtsPageState extends State<DebtsPage> {
  final _search = TextEditingController();
  String _sort = 'vencimento';

  @override
  void dispose() {
    _search.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final store = widget.store;
    final query = _search.text.trim().toLowerCase();
    final debts = store.debts.where((d) => query.isEmpty ||
        store.customerName(d.customerId).toLowerCase().contains(query) ||
        d.description.toLowerCase().contains(query)).toList();
    if (_sort == 'saldo') {
      debts.sort((a, b) => b.balance.compareTo(a.balance));
    } else if (_sort == 'nome') {
      debts.sort((a, b) => store.customerName(a.customerId).toLowerCase()
          .compareTo(store.customerName(b.customerId).toLowerCase()));
    } else {
      debts.sort((a, b) => a.due.compareTo(b.due));
    }
    return Column(children: [
      Padding(padding: const EdgeInsets.fromLTRB(12, 12, 12, 4), child: Row(children: [
        Expanded(child: TextField(
          controller: _search,
          onChanged: (_) => setState(() {}),
          decoration: InputDecoration(
            hintText: 'Buscar por cliente ou descrição',
            prefixIcon: const Icon(Icons.search),
            filled: true,
            fillColor: Colors.white,
            border: OutlineInputBorder(borderRadius: BorderRadius.circular(12)),
          ),
        )),
        const SizedBox(width: 8),
        DropdownButton<String>(
          value: _sort,
          items: const [
            DropdownMenuItem(value: 'vencimento', child: Text('Vencimento')),
            DropdownMenuItem(value: 'saldo', child: Text('Maior saldo')),
            DropdownMenuItem(value: 'nome', child: Text('Nome')),
          ],
          onChanged: (v) { if (v != null) setState(() => _sort = v); },
        ),
      ])),
      Expanded(child: debts.isEmpty
        ? Center(child: Text(store.debts.isEmpty
            ? 'Nenhum fiado lançado.'
            : 'Nenhum fiado encontrado para essa busca.'))
        : ListView(padding: const EdgeInsets.all(12), children: debts.map((d) {
          final color = d.status == 'Vencido'
              ? Colors.red
              : d.status == 'Perto de vencer' ? Colors.orange : Colors.green;
          final purchase = d.purchaseDate == null
              ? ''
              : 'Compra em ${dates.format(d.purchaseDate!)} • ';
          final matches = store.customers.where((x) => x.id == d.customerId);
          final customer = matches.isEmpty ? null : matches.first;
          return Card(color: Colors.white, child: ListTile(
            leading: CircleAvatar(
              backgroundColor: color.withOpacity(.12),
              child: Icon(Icons.receipt_long, color: color),
            ),
            title: Text(store.customerName(d.customerId)),
            subtitle: Text('${d.description} • ${purchase}Vence ${dates.format(d.due)}\n${d.status} • Saldo ${money.format(d.balance)}'),
            isThreeLine: true,
            onTap: customer == null ? null : () => _openCustomerDetail(context, store, customer),
            trailing: Row(mainAxisSize: MainAxisSize.min, children: [
              IconButton(
                tooltip: 'Excluir fiado',
                icon: const Icon(Icons.delete_outline, color: Colors.red),
                onPressed: () => _confirmDeleteDebt(context, store, d),
              ),
              PopupMenuButton<String>(
                onSelected: (v) async {
                  if (v == 'pay') {
                    await _registerPayment(context, store, d);
                  } else if (v == 'add') {
                    _addDebt(context, store, initialCustomerId: d.customerId);
                  } else if (v == 'remind' && customer != null) {
                    await _chargeCustomer(context, store, customer, debt: d);
                  } else if (v == 'statement' && customer != null) {
                    await _shareTextDialog(context, 'Extrato de ${customer.name}',
                        _statementText(store, customer), phone: customer.phone);
                  }
                },
                itemBuilder: (_) => const [
                  PopupMenuItem(value: 'add', child: Text('Adicionar fiado para este cliente')),
                  PopupMenuItem(value: 'pay', child: Text('Registrar pagamento')),
                  PopupMenuItem(value: 'remind', child: Text('Cobrar no WhatsApp')),
                  PopupMenuItem(value: 'statement', child: Text('Extrato do cliente')),
                ],
              ),
            ]),
          ));
        }).toList())),
    ]);
  }
}

'''
s, _debts_count = re.subn(
    r'class DebtsPage extends StatelessWidget \{.*?(?=\nFuture<void> _confirmDeleteDebt\()',
    lambda match: _debts_page,
    s,
    count=1,
    flags=re.S,
)
if _debts_count != 1:
    raise SystemExit("Não foi possível atualizar a tela de fiados (busca).")

# Gestão ganha configurações da loja (nome + Pix), backup/restaurar e botão
# de verificar atualização, mantendo precificação e resumo financeiro.
_tools_page = r'''
class ToolsPage extends StatefulWidget {
  const ToolsPage({super.key, required this.store});
  final AppStore store;
  @override
  State<ToolsPage> createState() => _ToolsPageState();
}

class _ToolsPageState extends State<ToolsPage> {
  final cost = TextEditingController(text: '50');
  final expenses = TextEditingController(text: '5');
  final margin = TextEditingController(text: '30');
  final tax = TextEditingController(text: '8');
  late final TextEditingController shopName;
  late final TextEditingController pixKey;

  @override
  void initState() {
    super.initState();
    shopName = TextEditingController(text: widget.store.shopName);
    pixKey = TextEditingController(text: widget.store.pixKey);
  }

  @override
  void dispose() {
    cost.dispose();
    expenses.dispose();
    margin.dispose();
    tax.dispose();
    shopName.dispose();
    pixKey.dispose();
    super.dispose();
  }

  double get n => double.tryParse(cost.text.replaceAll(',', '.')) ?? 0;
  double get e => double.tryParse(expenses.text.replaceAll(',', '.')) ?? 0;
  double get m => (double.tryParse(margin.text.replaceAll(',', '.')) ?? 0) / 100;
  double get t => (double.tryParse(tax.text.replaceAll(',', '.')) ?? 0) / 100;
  double get price => (1 - m - t) <= 0 ? 0 : (n + e) / (1 - m - t);

  Widget _sectionTitle(String title) => Padding(
    padding: const EdgeInsets.only(top: 22, bottom: 10),
    child: Text(title, style: const TextStyle(fontSize: 20, fontWeight: FontWeight.bold)),
  );

  @override
  Widget build(BuildContext context) {
    final store = widget.store;
    return ListView(padding: const EdgeInsets.all(16), children: [
      const Text('Configurações da loja', style: TextStyle(fontSize: 21, fontWeight: FontWeight.bold)),
      const Text('Usadas nas cobranças pelo WhatsApp, extratos e recibos.'),
      const SizedBox(height: 14),
      TextField(
        controller: shopName,
        decoration: InputDecoration(
          labelText: 'Nome da loja / comerciante',
          filled: true, fillColor: Colors.white,
          border: OutlineInputBorder(borderRadius: BorderRadius.circular(12)),
        ),
      ),
      const SizedBox(height: 10),
      TextField(
        controller: pixKey,
        decoration: InputDecoration(
          labelText: 'Chave Pix para receber',
          hintText: 'CPF, telefone, e-mail ou chave aleatória',
          filled: true, fillColor: Colors.white,
          border: OutlineInputBorder(borderRadius: BorderRadius.circular(12)),
        ),
      ),
      const SizedBox(height: 10),
      FilledButton.icon(
        onPressed: () async {
          store.shopName = shopName.text.trim();
          store.pixKey = pixKey.text.trim();
          await store.save();
          if (context.mounted) {
            ScaffoldMessenger.of(context).showSnackBar(
              const SnackBar(content: Text('Configurações salvas.')));
          }
        },
        icon: const Icon(Icons.save),
        label: const Text('Salvar configurações'),
      ),
      _sectionTitle('Backup dos dados'),
      Text(store.lastBackupAt == null
          ? 'Você ainda não fez backup. Se trocar ou perder o celular, os fiados somem junto. '
              'Exporte o backup e guarde o arquivo em local seguro.'
          : 'Último backup em ${dates.format(store.lastBackupAt!)}. '
              'Guarde o arquivo em local seguro (Drive, e-mail, WhatsApp para você mesmo).'),
      const SizedBox(height: 10),
      Row(children: [
        Expanded(child: FilledButton.icon(
          onPressed: () async {
            await _exportBackup(context, store);
            if (mounted) setState(() {});
          },
          icon: const Icon(Icons.upload_file),
          label: const Text('Exportar backup'),
        )),
        const SizedBox(width: 10),
        Expanded(child: OutlinedButton.icon(
          onPressed: () async {
            await _importBackup(context, store);
            if (mounted) {
              setState(() {
                shopName.text = store.shopName;
                pixKey.text = store.pixKey;
              });
            }
          },
          icon: const Icon(Icons.download),
          label: const Text('Restaurar backup'),
        )),
      ]),
      _sectionTitle('Atualização do aplicativo'),
      Text('Versão instalada: $_appVersionLabel'),
      const SizedBox(height: 10),
      OutlinedButton.icon(
        onPressed: () => _manualUpdateCheck(context),
        icon: const Icon(Icons.system_update),
        label: const Text('Verificar atualização'),
      ),
      _sectionTitle('Precificação inteligente'),
      const Text('Simulação gerencial. Confirme alíquotas e tratamento fiscal com seu contador.'),
      const SizedBox(height: 14),
      _numberField('Custo do produto (R\$)', cost, () => setState(() {})),
      _numberField('Despesas por unidade (R\$)', expenses, () => setState(() {})),
      _numberField('Margem desejada (%)', margin, () => setState(() {})),
      _numberField('Tributos estimados sobre venda (%)', tax, () => setState(() {})),
      const SizedBox(height: 12),
      Container(padding: const EdgeInsets.all(18), decoration: BoxDecoration(color: const Color(0xFFE5F5E9),
        borderRadius: BorderRadius.circular(18)), child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        const Text('PREÇO DE VENDA SUGERIDO', style: TextStyle(color: Color(0xFF176B37), fontWeight: FontWeight.bold)),
        const SizedBox(height: 6),
        Text(money.format(price), style: const TextStyle(fontSize: 30, fontWeight: FontWeight.bold, color: Color(0xFF176B37))),
        Text('Custo + despesas: ${money.format(n+e)} • Margem alvo: ${(m*100).toStringAsFixed(1)}%'),
      ])),
      _sectionTitle('Resumo financeiro'),
      _dreRow('Vendas lançadas (fiados)', store.debts.fold(0.0, (s, d) => s + d.amount)),
      _dreRow('Pagamentos recebidos', store.received),
      _dreRow('Contas ainda a receber', store.totalReceivable),
      _dreRow('Valores vencidos', store.overdue),
      const SizedBox(height: 10),
      const Text('Esta é uma visão inicial de contas a receber, não uma DRE contábil completa.',
        style: TextStyle(fontSize: 12, color: Colors.black54)),
    ]);
  }
}

'''
s, _tools_count = re.subn(
    r'class ToolsPage extends StatefulWidget \{.*?(?=\nWidget _numberField\()',
    lambda match: _tools_page,
    s,
    count=1,
    flags=re.S,
)
if _tools_count != 1:
    raise SystemExit("Não foi possível atualizar a tela de gestão.")

# Sobre com versão atual e botão manual de verificar atualização.
_about_dialog = r'''
void _showAbout(BuildContext context) => showDialog<void>(
  context: context,
  builder: (dialogContext) => AlertDialog(
    title: const Text('Fiado Fácil'),
    content: const Text('Versão $_appVersionLabel\n\n'
        'Controle de fiado para comerciantes: clientes, compras, vencimentos, '
        'cobrança pelo WhatsApp com Pix e backup dos dados.'),
    actions: [
      TextButton(onPressed: () => Navigator.pop(dialogContext), child: const Text('Fechar')),
      FilledButton.icon(
        onPressed: () {
          Navigator.pop(dialogContext);
          _manualUpdateCheck(context);
        },
        icon: const Icon(Icons.system_update),
        label: const Text('Verificar atualização'),
      ),
    ],
  ),
);

'''
s, _about_count = re.subn(
    r'void _showAbout\(BuildContext context\) => showAboutDialog\(.*?\n\n(?=class DashboardPage)',
    lambda match: _about_dialog,
    s,
    count=1,
    flags=re.S,
)
if _about_count != 1:
    raise SystemExit("Não foi possível atualizar o diálogo Sobre.")

main.write_text(s)
print("Versão 1.1.0: backup, WhatsApp com Pix, alertas, extrato, busca e atualização aplicados.")

# Novo nome do app: "Fiado Livre" (título de loja futuro:
# "Fiado Livre – Caderneta"). Motivo: já existe "Fiado Fácil" de outra
# empresa na Play Store; "Livre" comunica o diferencial (grátis até
# 50 clientes, sem login, sem propaganda no básico). Só muda o nome de exibição nos
# textos do app; package name/applicationId, repositório e release ficam
# como estão para preservar atualização por cima e os dados.
# Observação: o rótulo do ícone no Android (android:label) é gerado pelo
# workflow (flutter create --project-name fiado_facil) depois deste script,
# então trocá-lo exige um passo no workflow; ver relatório da entrega.
s = s.replace("Fiado Fácil", "Fiado Livre")
s = s.replace("fiado-facil-backup-", "fiado-livre-backup-")
main.write_text(s)
print("Nome de exibição atualizado para Fiado Livre.")

# Lembretes de cobrança: 3 dias antes, no dia e atrasados.
# O WhatsApp não permite envio silencioso automático a partir do app do
# comerciante (isso exigiria WhatsApp Business API + servidor). Então o app
# detecta quem está para vencer, mostra na seção "Para cobrar" da Início com
# mensagem pronta no tom certo e 1 toque abre o WhatsApp do cliente; o envio
# é o toque final do comerciante. Quem já foi lembrado hoje fica marcado
# para não repetir sem querer. Notificação local diária depende de
# POST_NOTIFICATIONS no manifest + desugaring no Gradle, gerados pelo
# workflow depois deste script; sem isso, o aviso é a seção na Início.
_reminder_store_patches = [
    (
        "  String shopName = '';\n  String pixKey = '';\n  DateTime? lastBackupAt;",
        "  String shopName = '';\n  String pixKey = '';\n  DateTime? lastBackupAt;\n"
        "  bool remindersEnabled = true;\n  final Set<String> remindedKeys = {};",
    ),
    (
        "    lastBackupAt = lastBackup == null ? null : DateTime.tryParse(lastBackup);",
        "    lastBackupAt = lastBackup == null ? null : DateTime.tryParse(lastBackup);\n"
        "    remindersEnabled = prefs!.getBool('remindersEnabled') ?? true;\n"
        "    remindedKeys.addAll(prefs!.getStringList('remindedKeys') ?? const []);",
    ),
    (
        "    await prefs?.setString('pixKey', pixKey);",
        "    await prefs?.setString('pixKey', pixKey);\n"
        "    await prefs?.setBool('remindersEnabled', remindersEnabled);\n"
        "    await prefs?.setStringList('remindedKeys', remindedKeys.toList());",
    ),
]
for _old, _new in _reminder_store_patches:
    if _old not in s:
        raise SystemExit(f"Trecho de lembretes não localizado: {_old[:60]}")
    s = s.replace(_old, _new, 1)

_reminder_helpers = r'''

String _reminderKey(String debtId) {
  final now = DateTime.now();
  return '$debtId|${now.year}-${now.month.toString().padLeft(2, '0')}-${now.day.toString().padLeft(2, '0')}';
}

bool _wasRemindedToday(AppStore store, String debtId) =>
    store.remindedKeys.contains(_reminderKey(debtId));

void _markReminded(AppStore store, Iterable<Debt> debts) {
  for (final d in debts) {
    store.remindedKeys.add(_reminderKey(d.id));
  }
  // Mantém só as marcações recentes para a lista não crescer sem fim.
  if (store.remindedKeys.length > 500) {
    final keys = store.remindedKeys.toList()..sort();
    store.remindedKeys.removeAll(keys.take(keys.length - 500));
  }
  store.save();
}
'''
s += _reminder_helpers

# Tom da mensagem conforme a proximidade do vencimento.
_old_charge_intro = """  final buffer = StringBuffer()
    ..writeln('Olá, ${customer.name}! Tudo bem?')
    ..writeln('Passando para lembrar do seu saldo em aberto'
        '${store.shopName.trim().isEmpty ? '' : ' aqui na ${store.shopName.trim()}'}: '
        '*${money.format(total)}*${due == null ? '' : ', com vencimento em ${dates.format(due)}'}.');"""
_new_charge_intro = """  final today = _dateOnly(DateTime.now());
  final daysLeft = due == null ? null : _dateOnly(due).difference(today).inDays;
  final opening = daysLeft == null
      ? 'Passando para lembrar do seu saldo em aberto'
      : daysLeft > 1
          ? 'Só um lembrete amigável: seu saldo em aberto vence em $daysLeft dias'
          : daysLeft == 1
              ? 'Só um lembrete amigável: seu saldo em aberto vence amanhã'
              : daysLeft == 0
                  ? 'Passando para lembrar que seu saldo em aberto vence hoje'
                  : 'Passando para lembrar do seu saldo em aberto, que venceu em ${dates.format(due!)}';
  final buffer = StringBuffer()
    ..writeln('Olá, ${customer.name}! Tudo bem?')
    ..writeln('$opening'
        '${store.shopName.trim().isEmpty ? '' : ' aqui na ${store.shopName.trim()}'}: '
        '*${money.format(total)}*${due == null || (daysLeft != null && daysLeft < 0) ? '' : ', com vencimento em ${dates.format(due)}'}.');"""
if _old_charge_intro not in s:
    raise SystemExit("Trecho da mensagem de cobrança não localizado.")
s = s.replace(_old_charge_intro, _new_charge_intro, 1)

# Ao cobrar, marca os fiados como lembrados hoje.
_old_charge_customer = """Future<void> _chargeCustomer(BuildContext context, AppStore store, Customer customer, {Debt? debt}) async {
  final message = _chargeMessage(store, customer, debt: debt);"""
_new_charge_customer = """Future<void> _chargeCustomer(BuildContext context, AppStore store, Customer customer, {Debt? debt}) async {
  final message = _chargeMessage(store, customer, debt: debt);
  _markReminded(store, debt != null ? [debt] : _openDebtsOf(store, customer.id));"""
if _old_charge_customer not in s:
    raise SystemExit("Função de cobrança não localizada.")
s = s.replace(_old_charge_customer, _new_charge_customer, 1)

# Início: seção "Para cobrar" com vence em até 3 dias, vence hoje e
# atrasados; marca quem já foi lembrado hoje.
_old_alert_calls = """      _alertSection(context, 'Vence hoje', dueToday, Colors.orange, Icons.event_available),
      _alertSection(context, 'Atrasados', overdue, Colors.red, Icons.warning_amber),"""
_new_alert_calls = """      if (store.remindersEnabled) ...[
        if (dueSoon.isNotEmpty || dueToday.isNotEmpty || overdue.isNotEmpty) ...[
          const SizedBox(height: 18),
          const Text('Para cobrar', style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold)),
          const Text('Toque no balão para abrir o WhatsApp do cliente com a mensagem pronta. '
              'Quem já foi lembrado hoje fica marcado.',
              style: TextStyle(color: Colors.black54, fontSize: 12)),
        ],
        _alertSection(context, 'Vence em até 3 dias', dueSoon, Colors.blue, Icons.schedule),
        _alertSection(context, 'Vence hoje', dueToday, Colors.orange, Icons.event_available),
        _alertSection(context, 'Atrasados', overdue, Colors.red, Icons.warning_amber),
      ],"""
if _old_alert_calls not in s:
    raise SystemExit("Chamadas de alerta da Início não localizadas.")
s = s.replace(_old_alert_calls, _new_alert_calls, 1)

_old_due_lists = """    final overdue = open.where((d) => _dateOnly(d.due).isBefore(today)).toList()
      ..sort((a, b) => a.due.compareTo(b.due));"""
_new_due_lists = """    final overdue = open.where((d) => _dateOnly(d.due).isBefore(today)).toList()
      ..sort((a, b) => a.due.compareTo(b.due));
    final dueSoon = open.where((d) {
      final days = _dateOnly(d.due).difference(today).inDays;
      return days >= 1 && days <= 3;
    }).toList()
      ..sort((a, b) => a.due.compareTo(b.due));"""
if _old_due_lists not in s:
    raise SystemExit("Listas de vencimento não localizadas.")
s = s.replace(_old_due_lists, _new_due_lists, 1)

_old_alert_subtitle = """          subtitle: Text('${d.description} • Vence ${dates.format(d.due)} • Saldo ${money.format(d.balance)}'),"""
_new_alert_subtitle = """          subtitle: Text('${d.description} • Vence ${dates.format(d.due)} • Saldo ${money.format(d.balance)}'
              '${_wasRemindedToday(store, d.id) ? '\\nLembrete enviado hoje ✓' : ''}'),"""
if _old_alert_subtitle not in s:
    raise SystemExit("Subtítulo do alerta não localizado.")
s = s.replace(_old_alert_subtitle, _new_alert_subtitle, 1)

_old_alert_icon = """            icon: const Icon(Icons.chat, color: Color(0xFF138442)),
            onPressed: () => _chargeCustomer(context, store, customer, debt: d),"""
_new_alert_icon = """            icon: Icon(_wasRemindedToday(store, d.id) ? Icons.mark_chat_read : Icons.chat,
                color: const Color(0xFF138442)),
            onPressed: () => _chargeCustomer(context, store, customer, debt: d),"""
if _old_alert_icon not in s:
    raise SystemExit("Ícone de cobrança do alerta não localizado.")
s = s.replace(_old_alert_icon, _new_alert_icon, 1)

# Configuração para ligar/desligar os lembretes na tela de Gestão.
_old_tools_backup_title = """      _sectionTitle('Backup dos dados'),"""
_new_tools_backup_title = """      _sectionTitle('Lembretes de cobrança'),
      SwitchListTile(
        contentPadding: EdgeInsets.zero,
        title: const Text('Mostrar "Para cobrar" na Início'),
        subtitle: const Text('Quem vence em até 3 dias, vence hoje e atrasados, '
            'com mensagem pronta para o WhatsApp do cliente.'),
        value: store.remindersEnabled,
        onChanged: (v) async {
          store.remindersEnabled = v;
          await store.save();
          if (mounted) setState(() {});
        },
      ),
      _sectionTitle('Backup dos dados'),"""
if _old_tools_backup_title not in s:
    raise SystemExit("Seção de backup da Gestão não localizada.")
s = s.replace(_old_tools_backup_title, _new_tools_backup_title, 1)

main.write_text(s)
print("Lembretes de cobrança (3 dias antes, no dia e atrasados) aplicados.")

# ---------------------------------------------------------------------------
# Versão 1.1.1: editar fiado e uma linha por cliente na aba Fiados.
# Pedidos do Adriano ao testar a 1.1.0: corrigir um fiado lançado errado
# (descrição, valor, data da compra, vencimento) direto no detalhe do
# cliente, e agrupar os fiados do mesmo cliente num card só na aba Fiados
# (antes cada compra virava uma linha). Nenhum dado muda de formato: a
# edição só atualiza os campos existentes do lançamento.
# ---------------------------------------------------------------------------

# Métodos de edição na store. O valor nunca fica menor que o já pago:
# o diálogo bloqueia com mensagem clara e aqui há uma trava de segurança
# para o saldo nunca ficar negativo.
_old_delete_debt = """  void deleteDebt(String debtId) {
    debts.removeWhere((d) => d.id == debtId);
    save();
  }"""
_new_delete_debt = """  void deleteDebt(String debtId) {
    debts.removeWhere((d) => d.id == debtId);
    save();
  }

  void updateDebt(Debt debt, {required String description, required double amount,
      required DateTime due, DateTime? purchaseDate}) {
    debt.description = description;
    debt.amount = amount < debt.paid ? debt.paid : amount;
    debt.due = due;
    debt.purchaseDate = purchaseDate;
    save();
  }

  void updateCustomer(Customer customer, {required String name, required String phone}) {
    customer.name = name;
    customer.phone = phone;
    save();
  }"""
if _old_delete_debt not in s:
    raise SystemExit("Método deleteDebt não localizado (1.1.1).")
s = s.replace(_old_delete_debt, _new_delete_debt, 1)

# Diálogos de edição (fiado e cliente), no mesmo padrão visual do Novo fiado.
_edit_helpers = r'''

Future<void> _editDebt(BuildContext context, AppStore store, Debt debt) async {
  final description = TextEditingController(text: debt.description);
  final amount = TextEditingController(
      text: debt.amount.toStringAsFixed(2).replaceAll('.', ','));
  DateTime? purchaseDate = debt.purchaseDate;
  DateTime due = debt.due;
  String? error;

  double? parseAmount(String raw) {
    var t = raw.trim().replaceAll(' ', '').replaceAll('R\$', '');
    if (t.contains(',')) t = t.replaceAll('.', '').replaceAll(',', '.');
    return double.tryParse(t);
  }

  DateTime clampDate(DateTime d, DateTime first, DateTime last) =>
      d.isBefore(first) ? first : (d.isAfter(last) ? last : d);

  final ok = await showDialog<bool>(context: context, builder: (ctx) =>
      StatefulBuilder(builder: (ctx, set) => AlertDialog(
        title: const Text('Editar fiado'),
        content: SingleChildScrollView(child: Column(mainAxisSize: MainAxisSize.min, children: [
          TextField(controller: description,
              decoration: const InputDecoration(labelText: 'Descrição')),
          TextField(controller: amount,
              keyboardType: const TextInputType.numberWithOptions(decimal: true),
              decoration: const InputDecoration(labelText: 'Valor (R\$)')),
          if (debt.paid > 0) ...[
            const SizedBox(height: 6),
            Align(alignment: Alignment.centerLeft, child: Text(
              'Já pago neste fiado: ${money.format(debt.paid)}. '
              'O valor não pode ficar menor que isso.',
              style: const TextStyle(color: Colors.black54, fontSize: 12))),
          ],
          const SizedBox(height: 10),
          Row(children: [const Text('Data da compra: '), TextButton(onPressed: () async {
            final first = DateTime.now().subtract(const Duration(days: 3650));
            final last = DateTime.now();
            final d = await showDatePicker(context: ctx,
                initialDate: clampDate(purchaseDate ?? last, first, last),
                firstDate: first, lastDate: last);
            if (d != null) set(() => purchaseDate = d);
          }, child: Text(purchaseDate == null ? 'Não informada' : dates.format(purchaseDate!)))]),
          Row(children: [const Text('Vencimento: '), TextButton(onPressed: () async {
            final first = DateTime.now().subtract(const Duration(days: 3650));
            final last = DateTime.now().add(const Duration(days: 3650));
            final d = await showDatePicker(context: ctx,
                initialDate: clampDate(due, first, last),
                firstDate: first, lastDate: last);
            if (d != null) set(() => due = d);
          }, child: Text(dates.format(due)))]),
          if (error != null) ...[
            const SizedBox(height: 8),
            Align(alignment: Alignment.centerLeft, child: Text(error!,
                style: const TextStyle(color: Colors.red, fontSize: 13))),
          ],
        ])),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false),
              child: const Text('Cancelar')),
          FilledButton(onPressed: () {
            final value = parseAmount(amount.text);
            if (value == null || value <= 0) {
              set(() => error = 'Informe um valor maior que zero.');
            } else if (value < debt.paid - 0.005) {
              set(() => error = 'Já foram pagos ${money.format(debt.paid)} neste fiado, '
                  'então o valor não pode ser menor que isso.');
            } else {
              Navigator.pop(ctx, true);
            }
          }, child: const Text('Salvar alterações')),
        ],
      )));
  final value = parseAmount(amount.text);
  if (ok == true && value != null && value > 0) {
    final desc = description.text.trim();
    store.updateDebt(debt,
        description: desc.isEmpty ? 'Compra' : desc,
        amount: value, due: due, purchaseDate: purchaseDate);
    if (context.mounted) {
      ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('Fiado atualizado.')));
    }
  }
  description.dispose();
  amount.dispose();
}

Future<void> _editCustomer(BuildContext context, AppStore store, Customer customer) async {
  final name = TextEditingController(text: customer.name);
  final phone = TextEditingController(text: customer.phone);
  String? error;
  final ok = await showDialog<bool>(context: context, builder: (ctx) =>
      StatefulBuilder(builder: (ctx, set) => AlertDialog(
        title: const Text('Editar cliente'),
        content: SingleChildScrollView(child: Column(mainAxisSize: MainAxisSize.min, children: [
          TextField(controller: name,
              decoration: const InputDecoration(labelText: 'Nome')),
          TextField(controller: phone,
              keyboardType: TextInputType.phone,
              decoration: const InputDecoration(labelText: 'WhatsApp / telefone')),
          if (error != null) ...[
            const SizedBox(height: 8),
            Align(alignment: Alignment.centerLeft, child: Text(error!,
                style: const TextStyle(color: Colors.red, fontSize: 13))),
          ],
        ])),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false),
              child: const Text('Cancelar')),
          FilledButton(onPressed: () {
            if (name.text.trim().isEmpty) {
              set(() => error = 'Informe o nome do cliente.');
            } else {
              Navigator.pop(ctx, true);
            }
          }, child: const Text('Salvar alterações')),
        ],
      )));
  if (ok == true && name.text.trim().isNotEmpty) {
    store.updateCustomer(customer, name: name.text.trim(), phone: phone.text.trim());
    if (context.mounted) {
      ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('Cliente atualizado.')));
    }
  }
  name.dispose();
  phone.dispose();
}
'''
s += _edit_helpers

# Detalhe do cliente: botão de editar o cliente na barra superior e, em
# cada compra, Editar / Excluir ao lado de Registrar pagamento. A exclusão
# fica por compra aqui, já que o card agrupado da aba Fiados não exclui.
_old_detail_appbar = "        appBar: AppBar(title: Text(customer.name)),"
_new_detail_appbar = """        appBar: AppBar(title: Text(customer.name), actions: [
          IconButton(
            tooltip: 'Editar cliente',
            icon: const Icon(Icons.edit_outlined),
            onPressed: () => _editCustomer(context, store, customer),
          ),
        ]),"""
if _old_detail_appbar not in s:
    raise SystemExit("Barra do detalhe do cliente não localizada (1.1.1).")
s = s.replace(_old_detail_appbar, _new_detail_appbar, 1)

_old_detail_actions = """                if (d.balance > 0)
                  Align(alignment: Alignment.centerRight, child: TextButton.icon(
                    onPressed: () => _registerPayment(context, store, d),
                    icon: const Icon(Icons.payments_outlined),
                    label: const Text('Registrar pagamento'),
                  )),"""
_new_detail_actions = """                Align(alignment: Alignment.centerRight, child: Wrap(spacing: 4, children: [
                  TextButton.icon(
                    onPressed: () => _editDebt(context, store, d),
                    icon: const Icon(Icons.edit_outlined),
                    label: const Text('Editar'),
                  ),
                  TextButton.icon(
                    onPressed: () => _confirmDeleteDebt(context, store, d),
                    icon: const Icon(Icons.delete_outline, color: Colors.red),
                    label: const Text('Excluir', style: TextStyle(color: Colors.red)),
                  ),
                  if (d.balance > 0)
                    TextButton.icon(
                      onPressed: () => _registerPayment(context, store, d),
                      icon: const Icon(Icons.payments_outlined),
                      label: const Text('Registrar pagamento'),
                    ),
                ])),"""
if _old_detail_actions not in s:
    raise SystemExit("Ações da compra no detalhe não localizadas (1.1.1).")
s = s.replace(_old_detail_actions, _new_detail_actions, 1)

# Aba Fiados: uma linha por cliente. O card soma o saldo em aberto, conta
# as compras em aberto e mostra o vencimento mais próximo e o status mais
# urgente; tocar abre o detalhe, onde cada compra pode ser editada, paga
# ou excluída. Cliente com tudo pago continua na lista (histórico), no fim
# da ordenação por vencimento, com status Quitado.
_debts_page_grouped = r'''
class _CustomerDebtGroup {
  _CustomerDebtGroup(this.customer, this.debts);
  final Customer customer;
  final List<Debt> debts;
  List<Debt> get open => debts.where((d) => d.balance > 0).toList()
    ..sort((a, b) => a.due.compareTo(b.due));
  double get balance => debts.fold(0.0, (s, d) => s + d.balance);
  DateTime? get nearestDue => open.isEmpty ? null : open.first.due;
  String get status {
    if (balance <= 0) return 'Quitado';
    final today = _dateOnly(DateTime.now());
    if (open.any((d) => _dateOnly(d.due).isBefore(today))) return 'Vencido';
    if (open.any((d) => _dateOnly(d.due) == today)) return 'Vence hoje';
    if (open.any((d) => _dateOnly(d.due).difference(today).inDays <= 3)) {
      return 'Perto de vencer';
    }
    return 'Em dia';
  }
}

class DebtsPage extends StatefulWidget {
  const DebtsPage({super.key, required this.store});
  final AppStore store;
  @override
  State<DebtsPage> createState() => _DebtsPageState();
}

class _DebtsPageState extends State<DebtsPage> {
  final _search = TextEditingController();
  String _sort = 'vencimento';

  @override
  void dispose() {
    _search.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final store = widget.store;
    final query = _search.text.trim().toLowerCase();
    final groups = <_CustomerDebtGroup>[];
    for (final customer in store.customers) {
      final debts = store.debts.where((d) => d.customerId == customer.id).toList();
      if (debts.isEmpty) continue;
      if (query.isNotEmpty &&
          !customer.name.toLowerCase().contains(query) &&
          !debts.any((d) => d.description.toLowerCase().contains(query))) {
        continue;
      }
      groups.add(_CustomerDebtGroup(customer, debts));
    }
    if (_sort == 'saldo') {
      groups.sort((a, b) => b.balance.compareTo(a.balance));
    } else if (_sort == 'nome') {
      groups.sort((a, b) => a.customer.name.toLowerCase()
          .compareTo(b.customer.name.toLowerCase()));
    } else {
      groups.sort((a, b) {
        final ad = a.nearestDue;
        final bd = b.nearestDue;
        if (ad == null && bd == null) {
          return a.customer.name.toLowerCase().compareTo(b.customer.name.toLowerCase());
        }
        if (ad == null) return 1;
        if (bd == null) return -1;
        return ad.compareTo(bd);
      });
    }
    return Column(children: [
      Padding(padding: const EdgeInsets.fromLTRB(12, 12, 12, 4), child: Row(children: [
        Expanded(child: TextField(
          controller: _search,
          onChanged: (_) => setState(() {}),
          decoration: InputDecoration(
            hintText: 'Buscar por cliente ou descrição',
            prefixIcon: const Icon(Icons.search),
            filled: true,
            fillColor: Colors.white,
            border: OutlineInputBorder(borderRadius: BorderRadius.circular(12)),
          ),
        )),
        const SizedBox(width: 8),
        DropdownButton<String>(
          value: _sort,
          items: const [
            DropdownMenuItem(value: 'vencimento', child: Text('Vencimento')),
            DropdownMenuItem(value: 'saldo', child: Text('Maior saldo')),
            DropdownMenuItem(value: 'nome', child: Text('Nome')),
          ],
          onChanged: (v) { if (v != null) setState(() => _sort = v); },
        ),
      ])),
      Expanded(child: groups.isEmpty
        ? Center(child: Text(store.debts.isEmpty
            ? 'Nenhum fiado lançado.'
            : 'Nenhum fiado encontrado para essa busca.'))
        : ListView(padding: const EdgeInsets.all(12), children: groups.map((g) {
          final customer = g.customer;
          final status = g.status;
          final color = status == 'Vencido'
              ? Colors.red
              : (status == 'Vence hoje' || status == 'Perto de vencer')
                  ? Colors.orange
                  : status == 'Quitado' ? Colors.grey : Colors.green;
          final shown = (g.open.isEmpty ? g.debts : g.open)
              .map((d) => d.description).toSet().take(2).join(', ');
          final more = (g.open.isEmpty ? g.debts : g.open).length > 2 ? '…' : '';
          final count = g.open.length;
          final line1 = count == 0
              ? '$shown$more • Tudo pago'
              : '$shown$more • $count ${count == 1 ? 'compra' : 'compras'} em aberto';
          final line2 = '$status'
              '${g.nearestDue == null ? '' : ' • Vence ${dates.format(g.nearestDue!)}'}'
              ' • Saldo ${money.format(g.balance)}';
          return Card(color: Colors.white, child: ListTile(
            leading: CircleAvatar(
              backgroundColor: color.withOpacity(.12),
              child: Icon(Icons.receipt_long, color: color),
            ),
            title: Text(customer.name),
            subtitle: Text('$line1\n$line2'),
            isThreeLine: true,
            onTap: () => _openCustomerDetail(context, store, customer),
            trailing: PopupMenuButton<String>(
              onSelected: (v) async {
                if (v == 'add') {
                  _addDebt(context, store, initialCustomerId: customer.id);
                } else if (v == 'remind') {
                  await _chargeCustomer(context, store, customer);
                } else if (v == 'statement') {
                  await _shareTextDialog(context, 'Extrato de ${customer.name}',
                      _statementText(store, customer), phone: customer.phone);
                }
              },
              itemBuilder: (_) => [
                const PopupMenuItem(value: 'add',
                    child: Text('Adicionar fiado para este cliente')),
                if (g.balance > 0)
                  const PopupMenuItem(value: 'remind', child: Text('Cobrar no WhatsApp')),
                const PopupMenuItem(value: 'statement', child: Text('Extrato do cliente')),
              ],
            ),
          ));
        }).toList())),
    ]);
  }
}

'''
s, _grouped_count = re.subn(
    r'class DebtsPage extends StatefulWidget \{.*?(?=\nFuture<void> _confirmDeleteDebt\()',
    lambda match: _debts_page_grouped,
    s,
    count=1,
    flags=re.S,
)
if _grouped_count != 1:
    raise SystemExit("Não foi possível agrupar a tela de fiados por cliente (1.1.1).")

# Versão 1.1.1 sincronizada (pubspec + rótulo exibido no app/Sobre).
s = s.replace("'1.1.0'", "'1.1.1'")
_pubspec_111 = Path("pubspec.yaml")
_p111 = _pubspec_111.read_text()
if "version: 1.1.0+7" not in _p111:
    raise SystemExit("Versão do pubspec não localizada (1.1.1).")
_pubspec_111.write_text(_p111.replace("version: 1.1.0+7", "version: 1.1.1+8", 1))

main.write_text(s)
print("Versão 1.1.1: editar fiado/cliente e fiados agrupados por cliente aplicados.")

# ---------------------------------------------------------------------------
# Versão 1.1.2: pagamento com valor, data e saldo restante.
# Pedido do Adriano: "se a pessoa pagar colocar o valor que ela pagou o
# dia e ficar o saldo". O registro por compra já existia, mas só pedia o
# valor (data era sempre hoje, sem mostrar o saldo que fica) e só ficava
# dentro do detalhe. Agora o diálogo mostra saldo atual, valor pago, data
# do pagamento (editável) e saldo restante ao digitar; há botão de
# registrar pagamento no nível do cliente (detalhe, aba Clientes e menu da
# aba Fiados), distribuindo nas compras em aberto mais antigas primeiro.
# Nenhum formato de dado muda: o pagamento continua sendo um
# PaymentRecord (valor + data) dentro de cada compra.
# ---------------------------------------------------------------------------

# A store passa a aceitar a data do pagamento (antes era sempre hoje).
_pay_date_patches = [
    (
        "void pay(Debt debt, double amount) {",
        "void pay(Debt debt, double amount, {DateTime? date}) {",
    ),
    (
        "debt.payments.add(PaymentRecord(amount: applied, date: DateTime.now()));",
        "debt.payments.add(PaymentRecord(amount: applied, date: date ?? DateTime.now()));",
    ),
    # Recibo por compra mostra a data real do pagamento.
    (
        "String _receiptText(AppStore store, Customer customer, Debt debt, double amount) {",
        "String _receiptText(AppStore store, Customer customer, Debt debt, double amount, {DateTime? date}) {",
    ),
    (
        "'em ${dates.format(DateTime.now())}, referente a: ${debt.description}.')",
        "'em ${dates.format(date ?? DateTime.now())}, referente a: ${debt.description}.')",
    ),
    # Histórico em ordem de data, mesmo com pagamento lançado para trás.
    (
        "...d.payments.map((p) => Text(",
        "...([...d.payments]..sort((a, b) => a.date.compareTo(b.date))).map((p) => Text(",
    ),
    (
        "for (final p in d.payments) {",
        "for (final p in ([...d.payments]..sort((a, b) => a.date.compareTo(b.date)))) {",
    ),
]
for _old, _new in _pay_date_patches:
    if _old not in s:
        raise SystemExit(f"Trecho de pagamento não localizado (1.1.2): {_old[:60]}")
    s = s.replace(_old, _new, 1)

# Novo fluxo de pagamento: diálogo com valor + data + saldo restante,
# registro por compra e registro pelo cliente (distribui nas compras em
# aberto mais antigas primeiro, mantendo o histórico dentro de cada uma).
_payment_flow = r'''
double? _parseMoneyInput(String raw) {
  var t = raw.trim().replaceAll(' ', '').replaceAll('R\$', '');
  if (t.contains(',')) t = t.replaceAll('.', '').replaceAll(',', '.');
  return double.tryParse(t);
}

/// Diálogo de pagamento: valor pago, data do pagamento (padrão hoje,
/// editável) e o saldo que vai ficar, atualizado ao digitar. Valor maior
/// que o saldo, zero ou inválido é bloqueado com mensagem clara.
Future<({double amount, DateTime date})?> _paymentDialog(BuildContext context,
    {required String title, required double balance, String? subtitle}) async {
  final controller = TextEditingController(
      text: balance.toStringAsFixed(2).replaceAll('.', ','));
  DateTime date = DateTime.now();
  String? error;
  final result = await showDialog<({double amount, DateTime date})>(
      context: context,
      builder: (ctx) => StatefulBuilder(builder: (ctx, set) {
            final parsed = _parseMoneyInput(controller.text);
            final remaining = balance - (parsed ?? 0);
            return AlertDialog(
              title: Text(title),
              content: SingleChildScrollView(
                  child: Column(mainAxisSize: MainAxisSize.min, children: [
                if (subtitle != null) ...[
                  Align(alignment: Alignment.centerLeft, child: Text(subtitle,
                      style: const TextStyle(color: Colors.black54))),
                  const SizedBox(height: 8),
                ],
                Align(alignment: Alignment.centerLeft, child: Text(
                    'Saldo atual: ${money.format(balance)}',
                    style: const TextStyle(fontWeight: FontWeight.w600))),
                const SizedBox(height: 10),
                TextField(
                  controller: controller,
                  autofocus: true,
                  keyboardType: const TextInputType.numberWithOptions(decimal: true),
                  onChanged: (_) => set(() => error = null),
                  decoration: const InputDecoration(
                      labelText: 'Valor pago (R\$)', border: OutlineInputBorder()),
                ),
                const SizedBox(height: 6),
                Row(children: [
                  const Text('Data do pagamento: '),
                  TextButton(onPressed: () async {
                    final first = DateTime.now().subtract(const Duration(days: 3650));
                    final last = DateTime.now();
                    final picked = await showDatePicker(context: ctx,
                        initialDate: date, firstDate: first, lastDate: last);
                    if (picked != null) set(() => date = picked);
                  }, child: Text(dates.format(date))),
                ]),
                Align(alignment: Alignment.centerLeft, child: Text(
                    'Saldo que vai ficar: ${money.format(remaining < 0 ? 0 : remaining)}',
                    style: const TextStyle(fontSize: 16, fontWeight: FontWeight.bold))),
                if (parsed != null && parsed > balance + 0.005) ...[
                  const SizedBox(height: 6),
                  Align(alignment: Alignment.centerLeft, child: Text(
                      'O valor é maior que o saldo de ${money.format(balance)}.',
                      style: const TextStyle(color: Colors.red, fontSize: 13))),
                ],
                if (error != null) ...[
                  const SizedBox(height: 8),
                  Align(alignment: Alignment.centerLeft, child: Text(error!,
                      style: const TextStyle(color: Colors.red, fontSize: 13))),
                ],
              ])),
              actions: [
                TextButton(onPressed: () => Navigator.pop(ctx),
                    child: const Text('Cancelar')),
                FilledButton(onPressed: () {
                  final value = _parseMoneyInput(controller.text);
                  if (value == null || value <= 0) {
                    set(() => error = 'Informe um valor maior que zero.');
                  } else if (value > balance + 0.005) {
                    set(() => error = 'O valor é maior que o saldo de '
                        '${money.format(balance)}. Confira o valor pago.');
                  } else {
                    Navigator.pop(ctx, (amount: value, date: date));
                  }
                }, child: const Text('Salvar pagamento')),
              ],
            );
          }));
  controller.dispose();
  return result;
}

Future<void> _showReceiptDialog(BuildContext context, Customer customer, String receipt) async {
  await showDialog<void>(context: context, builder: (dialogContext) => AlertDialog(
    title: const Text('Pagamento registrado'),
    content: SingleChildScrollView(child: SelectableText(receipt)),
    actions: [
      TextButton(onPressed: () => Navigator.pop(dialogContext), child: const Text('Fechar')),
      TextButton.icon(
        onPressed: () async {
          Navigator.pop(dialogContext);
          await SharePlus.instance.share(ShareParams(text: receipt));
        },
        icon: const Icon(Icons.share),
        label: const Text('Compartilhar recibo'),
      ),
      if (_normalizePhone(customer.phone) != null)
        FilledButton.icon(
          onPressed: () {
            Navigator.pop(dialogContext);
            _openWhatsApp(context, customer.phone, receipt);
          },
          icon: const Icon(Icons.chat),
          label: const Text('Enviar no WhatsApp'),
        ),
    ],
  ));
}

Future<void> _registerPayment(BuildContext context, AppStore store, Debt debt) async {
  if (debt.balance <= 0) return;
  final payment = await _paymentDialog(context,
      title: 'Registrar pagamento',
      balance: debt.balance,
      subtitle: '${store.customerName(debt.customerId)} • ${debt.description}');
  if (payment == null || !context.mounted) return;
  final before = debt.paid;
  store.pay(debt, payment.amount, date: payment.date);
  final applied = debt.paid - before;
  if (applied <= 0 || !context.mounted) return;
  final matches = store.customers.where((c) => c.id == debt.customerId);
  final customer = matches.isEmpty ? null : matches.first;
  if (customer == null) return;
  await _showReceiptDialog(context, customer,
      _receiptText(store, customer, debt, applied, date: payment.date));
}

String _customerReceiptText(AppStore store, Customer customer, double amount,
    DateTime date, List<({Debt debt, double applied})> parts) {
  final buffer = StringBuffer()
    ..writeln('*Recibo de pagamento${store.shopName.trim().isEmpty ? '' : ' — ${store.shopName.trim()}'}*')
    ..writeln('Recebemos de ${customer.name} o valor de *${money.format(amount)}* '
        'em ${dates.format(date)}.');
  for (final part in parts) {
    buffer.writeln('• ${part.debt.description}: ${money.format(part.applied)}'
        '${part.debt.balance > 0 ? ' (saldo desta compra: ${money.format(part.debt.balance)})' : ' (quitada)'}');
  }
  final total = _customerBalance(store, customer.id);
  buffer
    ..writeln(total > 0
        ? 'Saldo total em aberto: ${money.format(total)}.'
        : 'Conta quitada. Saldo em aberto: ${money.format(0)}.')
    ..writeln('Obrigado!');
  return buffer.toString().trim();
}

/// Pagamento no nível do cliente: distribui o valor nas compras em aberto
/// mais antigas primeiro, registrando data e valor dentro de cada compra.
Future<void> _registerCustomerPayment(BuildContext context, AppStore store, Customer customer) async {
  final balance = _customerBalance(store, customer.id);
  if (balance <= 0) {
    if (context.mounted) {
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(
          content: Text('${customer.name} não tem saldo em aberto.')));
    }
    return;
  }
  final payment = await _paymentDialog(context,
      title: 'Registrar pagamento',
      balance: balance,
      subtitle: customer.name);
  if (payment == null || !context.mounted) return;
  final open = store.debts
      .where((d) => d.customerId == customer.id && d.balance > 0)
      .toList()
    ..sort((a, b) {
      final byPurchase = (a.purchaseDate ?? a.due).compareTo(b.purchaseDate ?? b.due);
      return byPurchase != 0 ? byPurchase : a.due.compareTo(b.due);
    });
  var remaining = payment.amount;
  final parts = <({Debt debt, double applied})>[];
  for (final debt in open) {
    if (remaining <= 0.005) break;
    final applied = remaining < debt.balance ? remaining : debt.balance;
    store.pay(debt, applied, date: payment.date);
    parts.add((debt: debt, applied: applied));
    remaining -= applied;
  }
  final totalApplied = parts.fold(0.0, (sum, p) => sum + p.applied);
  if (totalApplied <= 0 || !context.mounted) return;
  await _showReceiptDialog(context, customer,
      _customerReceiptText(store, customer, totalApplied, payment.date, parts));
}

'''
s, _payment_count = re.subn(
    r'Future<void> _registerPayment\(BuildContext context, AppStore store, Debt debt\) async \{.*?(?=\nString _backupJson\()',
    lambda match: _payment_flow,
    s,
    count=1,
    flags=re.S,
)
if _payment_count != 1:
    raise SystemExit("Não foi possível atualizar o registro de pagamento (1.1.2).")

# Acesso fácil: botão no detalhe do cliente, ícone na aba Clientes e item
# no menu do card agrupado da aba Fiados.
_detail_pay_anchor = """            OutlinedButton.icon(
              onPressed: () => _addDebt(context, store, initialCustomerId: customer.id),
              icon: const Icon(Icons.add_card),
              label: const Text('Adicionar fiado'),
            ),"""
_detail_pay_new = _detail_pay_anchor + """
            FilledButton.icon(
              onPressed: balance > 0
                  ? () => _registerCustomerPayment(context, store, customer)
                  : null,
              icon: const Icon(Icons.payments_outlined),
              label: const Text('Registrar pagamento'),
            ),"""
if _detail_pay_anchor not in s:
    raise SystemExit("Botões do detalhe do cliente não localizados (1.1.2).")
s = s.replace(_detail_pay_anchor, _detail_pay_new, 1)

_customers_pay_anchor = """              IconButton(
                tooltip: 'Excluir cliente',"""
_customers_pay_new = """              IconButton(
                tooltip: 'Registrar pagamento',
                icon: const Icon(Icons.payments_outlined, color: Color(0xFF138442)),
                onPressed: balance > 0
                    ? () => _registerCustomerPayment(context, store, c)
                    : null,
              ),
""" + _customers_pay_anchor
if _customers_pay_anchor not in s:
    raise SystemExit("Ações da aba Clientes não localizadas (1.1.2).")
s = s.replace(_customers_pay_anchor, _customers_pay_new, 1)

_fiados_pay_branch_anchor = """                } else if (v == 'remind') {
                  await _chargeCustomer(context, store, customer);"""
_fiados_pay_branch_new = """                } else if (v == 'pay') {
                  await _registerCustomerPayment(context, store, customer);
                } else if (v == 'remind') {
                  await _chargeCustomer(context, store, customer);"""
if _fiados_pay_branch_anchor not in s:
    raise SystemExit("Menu da aba Fiados não localizado (1.1.2).")
s = s.replace(_fiados_pay_branch_anchor, _fiados_pay_branch_new, 1)

_fiados_pay_item_anchor = """                if (g.balance > 0)
                  const PopupMenuItem(value: 'remind', child: Text('Cobrar no WhatsApp')),"""
_fiados_pay_item_new = """                if (g.balance > 0)
                  const PopupMenuItem(value: 'pay', child: Text('Registrar pagamento')),
""" + _fiados_pay_item_anchor
if _fiados_pay_item_anchor not in s:
    raise SystemExit("Itens do menu da aba Fiados não localizados (1.1.2).")
s = s.replace(_fiados_pay_item_anchor, _fiados_pay_item_new, 1)

# Versão 1.1.2 sincronizada (pubspec + rótulo exibido no app/Sobre).
s = s.replace("'1.1.1'", "'1.1.2'")
_pubspec_112 = Path("pubspec.yaml")
_p112 = _pubspec_112.read_text()
if "version: 1.1.1+8" not in _p112:
    raise SystemExit("Versão do pubspec não localizada (1.1.2).")
_pubspec_112.write_text(_p112.replace("version: 1.1.1+8", "version: 1.1.2+9", 1))

main.write_text(s)
print("Versão 1.1.2: pagamento com valor, data e saldo restante aplicado.")

# ---------------------------------------------------------------------------
# Versão 1.1.3: tela de Clientes limpa, só nome e saldo em aberto.
# Pedido do Adriano, com foto da aba Clientes: "Melhorar essa tela. Deixar
# apenas nome da pessoa e o saldo em aberto". O card mostrava telefone e
# saldo quebrados em várias linhas por causa dos 4 ícones de ação. Agora o
# card tem só o nome (trunca com reticências se for longo) e o saldo inteiro
# numa linha; tocar abre o detalhe, onde ficam todas as ações (cobrar no
# WhatsApp, adicionar fiado, registrar pagamento, extrato, editar). A
# exclusão do cliente, que só existia no card, vai para a barra do detalhe,
# com a mesma confirmação de antes. Busca e ordenação continuam iguais.
# Nenhum formato de dado muda.
# ---------------------------------------------------------------------------

_customers_page_clean = r'''
class CustomersPage extends StatefulWidget {
  const CustomersPage({super.key, required this.store});
  final AppStore store;
  @override
  State<CustomersPage> createState() => _CustomersPageState();
}

class _CustomersPageState extends State<CustomersPage> {
  final _search = TextEditingController();
  String _sort = 'nome';

  @override
  void dispose() {
    _search.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final store = widget.store;
    final query = _search.text.trim().toLowerCase();
    final customers = store.customers
        .where((c) => query.isEmpty ||
            c.name.toLowerCase().contains(query) || c.phone.contains(query))
        .toList();
    if (_sort == 'saldo') {
      customers.sort((a, b) =>
          _customerBalance(store, b.id).compareTo(_customerBalance(store, a.id)));
    } else {
      customers.sort((a, b) => a.name.toLowerCase().compareTo(b.name.toLowerCase()));
    }
    return Column(children: [
      Padding(padding: const EdgeInsets.fromLTRB(12, 12, 12, 4), child: Row(children: [
        Expanded(child: TextField(
          controller: _search,
          onChanged: (_) => setState(() {}),
          decoration: InputDecoration(
            hintText: 'Buscar cliente',
            prefixIcon: const Icon(Icons.search),
            filled: true,
            fillColor: Colors.white,
            border: OutlineInputBorder(borderRadius: BorderRadius.circular(12)),
          ),
        )),
        const SizedBox(width: 8),
        DropdownButton<String>(
          value: _sort,
          items: const [
            DropdownMenuItem(value: 'nome', child: Text('Nome')),
            DropdownMenuItem(value: 'saldo', child: Text('Maior saldo')),
          ],
          onChanged: (v) { if (v != null) setState(() => _sort = v); },
        ),
      ])),
      Expanded(child: customers.isEmpty
        ? Center(child: Text(store.customers.isEmpty
            ? 'Nenhum cliente cadastrado. Toque em Cliente para começar.'
            : 'Nenhum cliente encontrado para essa busca.'))
        : ListView(padding: const EdgeInsets.all(12), children: customers.map((c) {
          final balance = _customerBalance(store, c.id);
          final settled = balance <= 0;
          return Card(color: Colors.white, child: InkWell(
            borderRadius: BorderRadius.circular(12),
            onTap: () => _openCustomerDetail(context, store, c),
            child: Padding(
              padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 14),
              child: Row(children: [
                Expanded(child: Text(c.name,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w600))),
                const SizedBox(width: 12),
                Column(crossAxisAlignment: CrossAxisAlignment.end, children: [
                  const Text('Saldo',
                      style: TextStyle(color: Colors.black54, fontSize: 12)),
                  Text(money.format(balance),
                      maxLines: 1,
                      softWrap: false,
                      style: TextStyle(
                          fontSize: 17,
                          fontWeight: FontWeight.bold,
                          color: settled ? Colors.black38 : const Color(0xFF138442))),
                ]),
              ]),
            ),
          ));
        }).toList())),
    ]);
  }
}

'''
s, _customers_clean_count = re.subn(
    r'class CustomersPage extends StatefulWidget \{.*?(?=\nFuture<void> _confirmDeleteCustomer\()',
    lambda match: _customers_page_clean,
    s,
    count=1,
    flags=re.S,
)
if _customers_clean_count != 1:
    raise SystemExit("Não foi possível simplificar a tela de clientes (1.1.3).")

# Excluir cliente passa para a barra do detalhe (ao lado de Editar), com a
# mesma confirmação; se excluir de verdade, volta para a lista.
_old_detail_actions_bar = """        appBar: AppBar(title: Text(customer.name), actions: [
          IconButton(
            tooltip: 'Editar cliente',
            icon: const Icon(Icons.edit_outlined),
            onPressed: () => _editCustomer(context, store, customer),
          ),
        ]),"""
_new_detail_actions_bar = """        appBar: AppBar(title: Text(customer.name), actions: [
          IconButton(
            tooltip: 'Editar cliente',
            icon: const Icon(Icons.edit_outlined),
            onPressed: () => _editCustomer(context, store, customer),
          ),
          IconButton(
            tooltip: 'Excluir cliente',
            icon: const Icon(Icons.delete_outline, color: Colors.red),
            onPressed: () async {
              await _confirmDeleteCustomer(context, store, customer, balance);
              if (!context.mounted) return;
              if (!store.customers.any((c) => c.id == customer.id)) {
                Navigator.of(context).pop();
              }
            },
          ),
        ]),"""
if _old_detail_actions_bar not in s:
    raise SystemExit("Barra do detalhe do cliente não localizada (1.1.3).")
s = s.replace(_old_detail_actions_bar, _new_detail_actions_bar, 1)

# Versão 1.1.3 sincronizada (pubspec + rótulo exibido no app/Sobre).
s = s.replace("'1.1.2'", "'1.1.3'")
_pubspec_113 = Path("pubspec.yaml")
_p113 = _pubspec_113.read_text()
if "version: 1.1.2+9" not in _p113:
    raise SystemExit("Versão do pubspec não localizada (1.1.3).")
_pubspec_113.write_text(_p113.replace("version: 1.1.2+9", "version: 1.1.3+10", 1))

main.write_text(s)
print("Versão 1.1.3: tela de clientes só com nome e saldo aplicada.")

# ---------------------------------------------------------------------------
# Versão 1.2.0: aba "Vendas" (vendas do dia, bem básica).
# Pedido do Adriano, depois de aprovar a tela limpa de Clientes: "Deixar
# uma aba com opção de colocar as vendas do dia. Mas bem básica apenas data
# e valor e sistema ir somando e ter opção depois de tirar relatório de
# venda por mês, dia, semana. Colocar ali igual inicio, clientes, fiado,
# gestão. Depois do início deixar aba vendas do dia".
# Vendas são registros separados dos fiados: lançar venda não mexe no
# saldo de nenhum cliente. Ficam nas mesmas shared_preferences (chave
# 'sales'), entram no backup e backup antigo sem vendas restaura normal.
# ---------------------------------------------------------------------------

# Modelo da venda: só data e valor, como ele pediu.
_sale_model = r'''
class SaleRecord {
  SaleRecord({required this.id, required this.amount, required this.date});
  final String id;
  double amount;
  DateTime date;
  Map<String, dynamic> toJson() =>
      {'id': id, 'amount': amount, 'date': date.toIso8601String()};
  factory SaleRecord.fromJson(Map<String, dynamic> j) => SaleRecord(
    id: (j['id'] ?? '').toString(),
    amount: (j['amount'] as num?)?.toDouble() ?? 0,
    date: DateTime.tryParse((j['date'] ?? '').toString()) ?? DateTime.now());
}

'''
if "class SaleRecord" not in s:
    s = s.replace("class PaymentRecord {", _sale_model + "class PaymentRecord {", 1)

_sale_store_patches = [
    (
        "  final List<Customer> customers = [];\n  final List<Debt> debts = [];",
        "  final List<Customer> customers = [];\n  final List<Debt> debts = [];\n"
        "  final List<SaleRecord> sales = [];",
    ),
    (
        "    if (d != null) debts.addAll((jsonDecode(d) as List).map((x) => Debt.fromJson(x)));\n"
        "    shopName = prefs!.getString('shopName') ?? '';",
        "    if (d != null) debts.addAll((jsonDecode(d) as List).map((x) => Debt.fromJson(x)));\n"
        "    final v = prefs!.getString('sales');\n"
        "    if (v != null) {\n"
        "      sales.addAll((jsonDecode(v) as List)\n"
        "          .map((x) => SaleRecord.fromJson(Map<String, dynamic>.from(x as Map))));\n"
        "    }\n"
        "    shopName = prefs!.getString('shopName') ?? '';",
    ),
    (
        "    await prefs?.setString('debts', jsonEncode(debts.map((x) => x.toJson()).toList()));",
        "    await prefs?.setString('debts', jsonEncode(debts.map((x) => x.toJson()).toList()));\n"
        "    await prefs?.setString('sales', jsonEncode(sales.map((x) => x.toJson()).toList()));",
    ),
    (
        "  String customerName(String id) =>",
        "  void addSale(double amount, DateTime date) {\n"
        "    sales.add(SaleRecord(\n"
        "        id: DateTime.now().microsecondsSinceEpoch.toString(),\n"
        "        amount: amount,\n"
        "        date: _dateOnly(date)));\n"
        "    save();\n"
        "  }\n"
        "\n"
        "  void updateSale(SaleRecord sale, double amount, DateTime date) {\n"
        "    sale.amount = amount;\n"
        "    sale.date = _dateOnly(date);\n"
        "    save();\n"
        "  }\n"
        "\n"
        "  void deleteSale(SaleRecord sale) {\n"
        "    sales.remove(sale);\n"
        "    save();\n"
        "  }\n"
        "\n"
        "  String customerName(String id) =>",
    ),
]
for _old, _new in _sale_store_patches:
    if _old not in s:
        raise SystemExit(f"Trecho de vendas não localizado (1.2.0): {_old[:60]}")
    s = s.replace(_old, _new, 1)

# Backup passa a incluir as vendas; backup antigo, sem o campo 'sales',
# restaura normalmente (vendas vazias).
_backup_sales_patches = [
    (
        """  'customers': store.customers.map((c) => c.toJson()).toList(),
  'debts': store.debts.map((d) => d.toJson()).toList(),
});""",
        """  'customers': store.customers.map((c) => c.toJson()).toList(),
  'debts': store.debts.map((d) => d.toJson()).toList(),
  'sales': store.sales.map((v) => v.toJson()).toList(),
});""",
    ),
    (
        "({int customers, int debts}) _restoreBackup(AppStore store, String content) {",
        "({int customers, int debts, int sales}) _restoreBackup(AppStore store, String content) {",
    ),
    (
        """  final debts = rawDebts
      .map((x) => Debt.fromJson(Map<String, dynamic>.from(x as Map)))
      .toList();""",
        """  final debts = rawDebts
      .map((x) => Debt.fromJson(Map<String, dynamic>.from(x as Map)))
      .toList();
  final rawSales = decoded['sales'];
  final sales = rawSales is List
      ? rawSales
          .map((x) => SaleRecord.fromJson(Map<String, dynamic>.from(x as Map)))
          .toList()
      : <SaleRecord>[];""",
    ),
    (
        """  store.debts
    ..clear()
    ..addAll(debts);""",
        """  store.debts
    ..clear()
    ..addAll(debts);
  store.sales
    ..clear()
    ..addAll(sales);""",
    ),
    (
        "  return (customers: customers.length, debts: debts.length);",
        "  return (customers: customers.length, debts: debts.length, sales: sales.length);",
    ),
    (
        """  int customersCount;
  int debtsCount;""",
        """  int customersCount;
  int debtsCount;
  int salesCount;""",
    ),
    (
        """    customersCount = (decoded['customers'] as List).length;
    debtsCount = (decoded['debts'] as List).length;""",
        """    customersCount = (decoded['customers'] as List).length;
    debtsCount = (decoded['debts'] as List).length;
    salesCount = decoded['sales'] is List ? (decoded['sales'] as List).length : 0;""",
    ),
    (
        "    content: Text('O backup tem $customersCount cliente(s) e $debtsCount fiado(s).\\n\\n'",
        "    content: Text('O backup tem $customersCount cliente(s), $debtsCount fiado(s) "
        "e $salesCount venda(s).\\n\\n'",
    ),
    (
        "      content: Text('Backup restaurado: ${summary.customers} cliente(s) e ${summary.debts} fiado(s).')));",
        "      content: Text('Backup restaurado: ${summary.customers} cliente(s), "
        "${summary.debts} fiado(s) e ${summary.sales} venda(s).')));",
    ),
]
for _old, _new in _backup_sales_patches:
    if _old not in s:
        raise SystemExit(f"Trecho de backup de vendas não localizado (1.2.0): {_old[:60]}")
    s = s.replace(_old, _new, 1)

# Nova aba "Vendas" logo depois de Início. Os índices das outras abas
# andam uma casa: Clientes 1->2, Fiados 2->3, Gestão 3->4 (inclusive os
# atalhos da tela inicial e o botão flutuante de cada aba).
_nav_patches = [
    (
        """      final pages = [
        DashboardPage(store: widget.store, onNavigate: (i) => setState(() => index = i)),
        CustomersPage(store: widget.store),
        DebtsPage(store: widget.store),
        ToolsPage(store: widget.store),
      ];""",
        """      final pages = [
        DashboardPage(store: widget.store, onNavigate: (i) => setState(() => index = i)),
        SalesPage(store: widget.store),
        CustomersPage(store: widget.store),
        DebtsPage(store: widget.store),
        ToolsPage(store: widget.store),
      ];""",
    ),
    (
        """            NavigationDestination(icon: Icon(Icons.home_outlined), selectedIcon: Icon(Icons.home), label: 'Início'),
            NavigationDestination(icon: Icon(Icons.people_outline), label: 'Clientes'),""",
        """            NavigationDestination(icon: Icon(Icons.home_outlined), selectedIcon: Icon(Icons.home), label: 'Início'),
            NavigationDestination(icon: Icon(Icons.point_of_sale_outlined), selectedIcon: Icon(Icons.point_of_sale), label: 'Vendas'),
            NavigationDestination(icon: Icon(Icons.people_outline), label: 'Clientes'),""",
    ),
    (
        """        floatingActionButton: index == 1
          ? FloatingActionButton.extended(onPressed: () => _addCustomer(context, widget.store),
              icon: const Icon(Icons.person_add), label: const Text('Cliente'))
          : index == 2
          ? FloatingActionButton.extended(onPressed: () => _addDebt(context, widget.store),
              icon: const Icon(Icons.add), label: const Text('Novo fiado'))
          : null,""",
        """        floatingActionButton: index == 1
          ? FloatingActionButton.extended(onPressed: () => _addSale(context, widget.store),
              icon: const Icon(Icons.add), label: const Text('Venda'))
          : index == 2
          ? FloatingActionButton.extended(onPressed: () => _addCustomer(context, widget.store),
              icon: const Icon(Icons.person_add), label: const Text('Cliente'))
          : index == 3
          ? FloatingActionButton.extended(onPressed: () => _addDebt(context, widget.store),
              icon: const Icon(Icons.add), label: const Text('Novo fiado'))
          : null,""",
    ),
    (
        "          onTap: () => onNavigate(3),",
        "          onTap: () => onNavigate(4),",
    ),
    (
        "      _actionTile(context, Icons.person_add_alt, 'Cadastrar cliente', 'Adicione um cliente e seu WhatsApp', () => onNavigate(1)),\n"
        "      _actionTile(context, Icons.add_card, 'Lançar novo fiado', 'Registre uma venda e vencimento', () => onNavigate(2)),\n"
        "      _actionTile(context, Icons.backup_outlined, 'Backup e configurações', 'Chave Pix, backup e atualização', () => onNavigate(3)),",
        "      _actionTile(context, Icons.point_of_sale_outlined, 'Lançar venda do dia', 'Registre o valor vendido hoje', () => onNavigate(1)),\n"
        "      _actionTile(context, Icons.person_add_alt, 'Cadastrar cliente', 'Adicione um cliente e seu WhatsApp', () => onNavigate(2)),\n"
        "      _actionTile(context, Icons.add_card, 'Lançar novo fiado', 'Registre uma venda e vencimento', () => onNavigate(3)),\n"
        "      _actionTile(context, Icons.backup_outlined, 'Backup e configurações', 'Chave Pix, backup e atualização', () => onNavigate(4)),",
    ),
]
for _old, _new in _nav_patches:
    if _old not in s:
        raise SystemExit(f"Trecho de navegação não localizado (1.2.0): {_old[:60]}")
    s = s.replace(_old, _new, 1)

# Tela de Vendas, diálogo de lançar/editar e relatório por período,
# acrescentados ao fim do main.dart. Layout limpo igual ao de Clientes:
# data e valor, sem poluição.
_sales_page = r'''

const List<String> _weekdayNames = [
  'segunda-feira', 'terça-feira', 'quarta-feira', 'quinta-feira',
  'sexta-feira', 'sábado', 'domingo',
];
const List<String> _monthNames = [
  'janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho',
  'julho', 'agosto', 'setembro', 'outubro', 'novembro', 'dezembro',
];

String _saleDayLabel(DateTime day) {
  final today = _dateOnly(DateTime.now());
  final d = _dateOnly(day);
  if (d == today) return 'Hoje • ${dates.format(d)}';
  if (d == today.subtract(const Duration(days: 1))) {
    return 'Ontem • ${dates.format(d)}';
  }
  if (d == today.add(const Duration(days: 1))) {
    return 'Amanhã • ${dates.format(d)}';
  }
  final weekday = _weekdayNames[d.weekday - 1];
  return '${weekday[0].toUpperCase()}${weekday.substring(1)} • ${dates.format(d)}';
}

Future<void> _addSale(BuildContext context, AppStore store) =>
    _saleDialog(context, store);

Future<void> _saleDialog(BuildContext context, AppStore store,
    {SaleRecord? existing}) async {
  final value = TextEditingController(
      text: existing == null
          ? ''
          : existing.amount.toStringAsFixed(2).replaceAll('.', ','));
  var date = existing?.date ?? _dateOnly(DateTime.now());
  String? error;
  await showDialog<void>(
    context: context,
    builder: (dialogContext) => StatefulBuilder(
      builder: (dialogContext, setDialogState) => AlertDialog(
        title: Text(existing == null ? 'Nova venda' : 'Editar venda'),
        content: Column(mainAxisSize: MainAxisSize.min, children: [
          TextField(
            controller: value,
            autofocus: true,
            keyboardType:
                const TextInputType.numberWithOptions(decimal: true),
            decoration: const InputDecoration(
              labelText: 'Valor da venda (R\$)',
              prefixText: 'R\$ ',
            ),
          ),
          const SizedBox(height: 10),
          Row(children: [
            const Text('Data: '),
            TextButton(
              onPressed: () async {
                final picked = await showDatePicker(
                  context: dialogContext,
                  initialDate: date,
                  firstDate: DateTime.now().subtract(const Duration(days: 3650)),
                  lastDate: DateTime.now().add(const Duration(days: 365)),
                );
                if (picked != null) setDialogState(() => date = picked);
              },
              child: Text(dates.format(date)),
            ),
          ]),
          if (error != null)
            Align(
              alignment: Alignment.centerLeft,
              child: Text(error!,
                  style: const TextStyle(color: Colors.red, fontSize: 13)),
            ),
        ]),
        actions: [
          TextButton(
              onPressed: () => Navigator.pop(dialogContext),
              child: const Text('Cancelar')),
          FilledButton(
            onPressed: () {
              final parsed = _parseMoneyInput(value.text);
              if (parsed == null || parsed <= 0) {
                setDialogState(
                    () => error = 'Coloque um valor maior que zero.');
                return;
              }
              if (existing == null) {
                store.addSale(parsed, date);
              } else {
                store.updateSale(existing, parsed, date);
              }
              Navigator.pop(dialogContext);
            },
            child: const Text('Salvar venda'),
          ),
        ],
      ),
    ),
  );
}

Future<void> _confirmDeleteSale(
    BuildContext context, AppStore store, SaleRecord sale) async {
  final confirmed = await showDialog<bool>(
    context: context,
    builder: (dialogContext) => AlertDialog(
      title: const Text('Excluir venda?'),
      content: Text(
          'Excluir a venda de ${money.format(sale.amount)} em ${dates.format(sale.date)}?'),
      actions: [
        TextButton(
            onPressed: () => Navigator.pop(dialogContext, false),
            child: const Text('Cancelar')),
        FilledButton(
          style: FilledButton.styleFrom(backgroundColor: Colors.red),
          onPressed: () => Navigator.pop(dialogContext, true),
          child: const Text('Excluir'),
        ),
      ],
    ),
  );
  if (confirmed == true) store.deleteSale(sale);
}

class SalesPage extends StatefulWidget {
  const SalesPage({super.key, required this.store});
  final AppStore store;
  @override
  State<SalesPage> createState() => _SalesPageState();
}

class _SalesPageState extends State<SalesPage> {
  String _period = 'dia';
  DateTime _anchor = _dateOnly(DateTime.now());

  /// Início (incluído) e fim (excluído) do período mostrado.
  /// Semana começa na segunda-feira.
  ({DateTime start, DateTime end}) get _range {
    final a = _dateOnly(_anchor);
    switch (_period) {
      case 'semana':
        final monday = a.subtract(Duration(days: a.weekday - 1));
        return (start: monday, end: monday.add(const Duration(days: 7)));
      case 'mes':
        return (
          start: DateTime(a.year, a.month, 1),
          end: DateTime(a.year, a.month + 1, 1),
        );
      default:
        return (start: a, end: a.add(const Duration(days: 1)));
    }
  }

  String get _periodLabel {
    final range = _range;
    switch (_period) {
      case 'semana':
        final sunday = range.end.subtract(const Duration(days: 1));
        return '${dates.format(range.start)} a ${dates.format(sunday)}';
      case 'mes':
        final month = _monthNames[range.start.month - 1];
        return '${month[0].toUpperCase()}${month.substring(1)} de ${range.start.year}';
      default:
        return _saleDayLabel(range.start);
    }
  }

  bool get _isCurrentPeriod {
    final today = _dateOnly(DateTime.now());
    final range = _range;
    return !today.isBefore(range.start) && today.isBefore(range.end);
  }

  void _move(int direction) {
    setState(() {
      final a = _dateOnly(_anchor);
      switch (_period) {
        case 'semana':
          _anchor = a.add(Duration(days: 7 * direction));
          break;
        case 'mes':
          _anchor = DateTime(a.year, a.month + direction, 1);
          break;
        default:
          _anchor = a.add(Duration(days: direction));
      }
    });
  }

  String _reportText(
      List<SaleRecord> sales, Map<DateTime, List<SaleRecord>> byDay) {
    final store = widget.store;
    final total = sales.fold(0.0, (sum, v) => sum + v.amount);
    final buffer = StringBuffer()
      ..writeln(
          '*Relatório de vendas${store.shopName.trim().isEmpty ? '' : ' — ${store.shopName.trim()}'}*')
      ..writeln('Período: $_periodLabel')
      ..writeln('------------------------------');
    if (sales.isEmpty) {
      buffer.writeln('Nenhuma venda neste período.');
    }
    final days = byDay.keys.toList()..sort();
    for (final day in days) {
      final daySales = byDay[day]!;
      final dayTotal = daySales.fold(0.0, (sum, v) => sum + v.amount);
      buffer.writeln(
          '${dates.format(day)}: ${money.format(dayTotal)} (${daySales.length} venda(s))');
    }
    buffer
      ..writeln('------------------------------')
      ..writeln('*Total do período: ${money.format(total)}*');
    return buffer.toString().trim();
  }

  @override
  Widget build(BuildContext context) {
    final store = widget.store;
    return AnimatedBuilder(
      animation: store,
      builder: (context, _) {
        final today = _dateOnly(DateTime.now());
        final todaySales = store.sales
            .where((v) => _dateOnly(v.date) == today)
            .toList();
        final todayTotal =
            todaySales.fold(0.0, (sum, v) => sum + v.amount);
        final range = _range;
        final periodSales = store.sales.where((v) {
          final d = _dateOnly(v.date);
          return !d.isBefore(range.start) && d.isBefore(range.end);
        }).toList()
          ..sort((a, b) {
            final byDate = _dateOnly(b.date).compareTo(_dateOnly(a.date));
            return byDate != 0 ? byDate : b.id.compareTo(a.id);
          });
        final periodTotal =
            periodSales.fold(0.0, (sum, v) => sum + v.amount);
        final byDay = <DateTime, List<SaleRecord>>{};
        for (final sale in periodSales) {
          byDay.putIfAbsent(_dateOnly(sale.date), () => []).add(sale);
        }
        final days = byDay.keys.toList()..sort((a, b) => b.compareTo(a));
        return ListView(
          padding: const EdgeInsets.fromLTRB(16, 16, 16, 96),
          children: [
            Container(
              padding: const EdgeInsets.all(20),
              decoration: BoxDecoration(
                gradient: const LinearGradient(
                    colors: [Color(0xFF087B39), Color(0xFF20B85A)]),
                borderRadius: BorderRadius.circular(22),
              ),
              child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Text('VENDAS DE HOJE',
                        style: TextStyle(
                            color: Colors.white70, letterSpacing: 1)),
                    const SizedBox(height: 8),
                    Text(money.format(todayTotal),
                        style: const TextStyle(
                            color: Colors.white,
                            fontSize: 32,
                            fontWeight: FontWeight.bold)),
                    const SizedBox(height: 6),
                    Text(
                        todaySales.length == 1
                            ? '1 venda lançada hoje'
                            : '${todaySales.length} vendas lançadas hoje',
                        style: const TextStyle(color: Colors.white)),
                  ]),
            ),
            const SizedBox(height: 14),
            Row(children: [
              Expanded(
                child: FilledButton.icon(
                  onPressed: () => _addSale(context, store),
                  icon: const Icon(Icons.add),
                  label: const Text('Venda'),
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: OutlinedButton.icon(
                  onPressed: () => _shareTextDialog(context,
                      'Relatório de vendas', _reportText(periodSales, byDay)),
                  icon: const Icon(Icons.share),
                  label: const Text('Relatório'),
                ),
              ),
            ]),
            const SizedBox(height: 18),
            SegmentedButton<String>(
              segments: const [
                ButtonSegment(value: 'dia', label: Text('Dia')),
                ButtonSegment(value: 'semana', label: Text('Semana')),
                ButtonSegment(value: 'mes', label: Text('Mês')),
              ],
              selected: {_period},
              onSelectionChanged: (selected) =>
                  setState(() => _period = selected.first),
            ),
            const SizedBox(height: 6),
            Row(children: [
              IconButton(
                tooltip: 'Período anterior',
                icon: const Icon(Icons.chevron_left),
                onPressed: () => _move(-1),
              ),
              Expanded(
                child: Text(_periodLabel,
                    textAlign: TextAlign.center,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(
                        fontSize: 16, fontWeight: FontWeight.bold)),
              ),
              IconButton(
                tooltip: 'Próximo período',
                icon: const Icon(Icons.chevron_right),
                onPressed: () => _move(1),
              ),
            ]),
            if (!_isCurrentPeriod)
              Align(
                child: TextButton(
                  onPressed: () =>
                      setState(() => _anchor = _dateOnly(DateTime.now())),
                  child: const Text('Voltar para hoje'),
                ),
              ),
            Card(
              color: Colors.white,
              child: Padding(
                padding:
                    const EdgeInsets.symmetric(horizontal: 16, vertical: 14),
                child: Row(children: [
                  const Expanded(
                    child: Text('Total do período',
                        style: TextStyle(fontSize: 16)),
                  ),
                  const SizedBox(width: 12),
                  Text(money.format(periodTotal),
                      maxLines: 1,
                      softWrap: false,
                      style: const TextStyle(
                          fontSize: 18,
                          fontWeight: FontWeight.bold,
                          color: Color(0xFF138442))),
                ]),
              ),
            ),
            const SizedBox(height: 8),
            if (periodSales.isEmpty)
              const Padding(
                padding: EdgeInsets.symmetric(vertical: 28),
                child: Center(
                  child: Text(
                      'Nenhuma venda neste período.\nToque em Venda para lançar.',
                      textAlign: TextAlign.center,
                      style: TextStyle(color: Colors.black54)),
                ),
              )
            else
              for (final day in days) ...[
                Padding(
                  padding: const EdgeInsets.fromLTRB(4, 14, 4, 6),
                  child: Row(children: [
                    Expanded(
                      child: Text(_saleDayLabel(day),
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: const TextStyle(
                              fontSize: 15, fontWeight: FontWeight.bold)),
                    ),
                    const SizedBox(width: 12),
                    Text(
                        money.format(byDay[day]!
                            .fold(0.0, (sum, v) => sum + v.amount)),
                        maxLines: 1,
                        softWrap: false,
                        style: const TextStyle(
                            fontWeight: FontWeight.bold,
                            color: Color(0xFF138442))),
                  ]),
                ),
                Card(
                  color: Colors.white,
                  child: Column(
                    children: [
                      for (final sale in byDay[day]!)
                        InkWell(
                          onTap: () =>
                              _saleDialog(context, store, existing: sale),
                          child: Padding(
                            padding: const EdgeInsets.symmetric(
                                horizontal: 16, vertical: 6),
                            child: Row(children: [
                              const Expanded(
                                child: Text('Venda',
                                    maxLines: 1,
                                    overflow: TextOverflow.ellipsis,
                                    style: TextStyle(fontSize: 16)),
                              ),
                              const SizedBox(width: 12),
                              Text(money.format(sale.amount),
                                  maxLines: 1,
                                  softWrap: false,
                                  style: const TextStyle(
                                      fontSize: 16,
                                      fontWeight: FontWeight.w600)),
                              IconButton(
                                tooltip: 'Excluir venda',
                                icon: const Icon(Icons.delete_outline,
                                    color: Colors.red),
                                onPressed: () =>
                                    _confirmDeleteSale(context, store, sale),
                              ),
                            ]),
                          ),
                        ),
                    ],
                  ),
                ),
              ],
          ],
        );
      },
    );
  }
}
'''
s += _sales_page

# Versão 1.2.0 sincronizada (pubspec + rótulo exibido no app/Sobre).
s = s.replace("'1.1.3'", "'1.2.0'")
_pubspec_120 = Path("pubspec.yaml")
_p120 = _pubspec_120.read_text()
if "version: 1.1.3+10" not in _p120:
    raise SystemExit("Versão do pubspec não localizada (1.2.0).")
_pubspec_120.write_text(_p120.replace("version: 1.1.3+10", "version: 1.2.0+11", 1))

main.write_text(s)
print("Versão 1.2.0: aba Vendas com relatório por dia, semana e mês aplicada.")

# ---------------------------------------------------------------------------
# Versão 1.2.1: precificação detalhada em linguagem simples.
# Pedido do Adriano, com foto da aba Gestão: "Detalhar melhor essa
# precificacao para pessoa entender melhor". A fórmula já estava certa
# (preço = (custo + despesas) / (1 - margem - tributos); no exemplo da
# foto, 55 / 0,62 = R$ 88,71) e foi mantida. O que muda é a explicação:
# detalhamento linha a linha em R$ fechando com o preço, frase-resumo,
# preço mínimo sem prejuízo, lucro em 10/100 unidades, ajuda sobre o que
# é margem, avisos para entradas impossíveis e formatação pt-BR.
# ---------------------------------------------------------------------------

# Leitura dos campos aceitando formato pt-BR (1.000,50) e sem esconder
# campo vazio/inválido atrás de zero.
_old_pricing_getters = r"""  double get n => double.tryParse(cost.text.replaceAll(',', '.')) ?? 0;
  double get e => double.tryParse(expenses.text.replaceAll(',', '.')) ?? 0;
  double get m => (double.tryParse(margin.text.replaceAll(',', '.')) ?? 0) / 100;
  double get t => (double.tryParse(tax.text.replaceAll(',', '.')) ?? 0) / 100;
  double get price => (1 - m - t) <= 0 ? 0 : (n + e) / (1 - m - t);"""
_new_pricing_getters = r"""  double? _fieldValue(TextEditingController controller) {
    var text = controller.text
        .trim()
        .replaceAll('R\$', '')
        .replaceAll('%', '')
        .trim();
    if (text.contains(',')) {
      text = text.replaceAll('.', '').replaceAll(',', '.');
    }
    return double.tryParse(text);
  }

  double get n => _fieldValue(cost) ?? 0;
  double get e => _fieldValue(expenses) ?? 0;
  double get m => (_fieldValue(margin) ?? 0) / 100;
  double get t => (_fieldValue(tax) ?? 0) / 100;
  double get price => (1 - m - t) <= 0 ? 0 : (n + e) / (1 - m - t);

  // Percentual em pt-BR, sem casa decimal desnecessária: 30%, 7,5%.
  String _pct(double fraction) {
    final rounded = (fraction * 1000).round() / 10;
    final text = rounded == rounded.roundToDouble()
        ? rounded.toStringAsFixed(0)
        : rounded.toStringAsFixed(1).replaceAll('.', ',');
    return '$text%';
  }

  Widget _priceRow(String label, int cents,
          {bool bold = false, Color? color}) =>
      Padding(
        padding: const EdgeInsets.symmetric(vertical: 3),
        child: Row(children: [
          Expanded(
            child: Text(label,
                style: TextStyle(
                    fontWeight: bold ? FontWeight.bold : FontWeight.normal,
                    color: color)),
          ),
          const SizedBox(width: 12),
          Text(money.format(cents / 100),
              maxLines: 1,
              softWrap: false,
              style: TextStyle(
                  fontWeight: bold ? FontWeight.bold : FontWeight.w600,
                  color: color)),
        ]),
      );

  Widget _pricingWarning(String message) => Container(
        width: double.infinity,
        padding: const EdgeInsets.all(16),
        decoration: BoxDecoration(
            color: const Color(0xFFFFF3E0),
            borderRadius: BorderRadius.circular(18)),
        child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
          const Icon(Icons.info_outline, color: Color(0xFF9C5700)),
          const SizedBox(width: 10),
          Expanded(child: Text(message)),
        ]),
      );

  Widget _pricingSection() {
    final costValue = _fieldValue(cost);
    final expensesValue = _fieldValue(expenses);
    final marginValue = _fieldValue(margin);
    final taxValue = _fieldValue(tax);
    String? problem;
    if (costValue == null ||
        expensesValue == null ||
        marginValue == null ||
        taxValue == null) {
      problem =
          'Preencha os quatro campos com números para ver o preço sugerido.';
    } else if (costValue < 0 ||
        expensesValue < 0 ||
        marginValue < 0 ||
        taxValue < 0) {
      problem =
          'Os valores não podem ser negativos. Confira os campos e tente de novo.';
    } else if (n + e <= 0) {
      problem =
          'Informe o custo do produto ou as despesas por unidade para calcular o preço.';
    } else if (m + t >= 1) {
      problem =
          'Margem + tributos somam ${_pct(m + t)} do preço de venda. '
          'Juntos, eles precisam ficar abaixo de 100%, senão não sobra '
          'nada para pagar o custo do produto.';
    }
    // Parcelas em centavos para a soma fechar exatamente com o preço.
    final priceCents = (price * 100).round();
    final costCents = (n * 100).round();
    final expensesCents = (e * 100).round();
    final taxCents = (price * t * 100).round();
    final profitCents = priceCents - costCents - expensesCents - taxCents;
    final profitFraction = priceCents > 0 ? profitCents / priceCents : 0.0;
    // Preço mínimo: cobre custo + despesas + tributos, com lucro zero.
    final minPrice = t >= 1 ? 0.0 : ((n + e) / (1 - t) * 100).round() / 100;
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      _sectionTitle('Precificação inteligente'),
      const Text(
          'Descubra por quanto vender para sobrar o lucro que você quer. '
          'Simulação gerencial: confirme alíquotas e tratamento fiscal '
          'com seu contador.'),
      const SizedBox(height: 14),
      _numberField('Custo do produto (R\$)', cost, () => setState(() {})),
      _numberField(
          'Despesas por unidade (R\$)', expenses, () => setState(() {})),
      _numberField('Margem desejada (%)', margin, () => setState(() {})),
      const Padding(
        padding: EdgeInsets.only(bottom: 10),
        child: Text(
            'Margem é a parte do preço de venda que sobra de lucro para '
            'você. Margem de 30% quer dizer que, de cada R\$ 100 '
            'vendidos, R\$ 30 são lucro. Não é o mesmo que só aumentar '
            'o custo em 30%.',
            style: TextStyle(fontSize: 13, color: Colors.black54)),
      ),
      _numberField(
          'Tributos estimados sobre venda (%)', tax, () => setState(() {})),
      const SizedBox(height: 12),
      if (problem != null)
        _pricingWarning(problem)
      else
        Container(
          padding: const EdgeInsets.all(18),
          decoration: BoxDecoration(
              color: const Color(0xFFE5F5E9),
              borderRadius: BorderRadius.circular(18)),
          child:
              Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            const Text('PREÇO DE VENDA SUGERIDO',
                style: TextStyle(
                    color: Color(0xFF176B37), fontWeight: FontWeight.bold)),
            const SizedBox(height: 6),
            Text(money.format(priceCents / 100),
                style: const TextStyle(
                    fontSize: 30,
                    fontWeight: FontWeight.bold,
                    color: Color(0xFF176B37))),
            const SizedBox(height: 8),
            const Text('De onde sai esse preço:',
                style: TextStyle(fontWeight: FontWeight.bold)),
            _priceRow('Custo do produto', costCents),
            _priceRow('Despesas por unidade', expensesCents),
            _priceRow(
                'Tributos estimados (${_pct(t)} do preço)', taxCents),
            _priceRow(
                'Lucro que sobra para você (${_pct(profitFraction)} do preço)',
                profitCents,
                color: const Color(0xFF176B37)),
            const Divider(),
            _priceRow('Total = preço sugerido', priceCents, bold: true),
            const SizedBox(height: 10),
            Text(
                'Vendindo a ${money.format(priceCents / 100)}, você paga '
                '${money.format((costCents + expensesCents) / 100)} de '
                'custo + despesas, separa ${money.format(taxCents / 100)} '
                'de tributos e sobram ${money.format(profitCents / 100)} '
                'de lucro por unidade.'),
            const SizedBox(height: 10),
            Text(
                'Preço mínimo para não ter prejuízo: '
                '${money.format(minPrice)} (cobre custo, despesas e '
                'tributos, com lucro zero). Abaixo disso, você perde '
                'dinheiro em cada venda.'),
            const SizedBox(height: 6),
            Text(
                'Vendendo 10 unidades nesse preço, o lucro é '
                '${money.format(profitCents * 10 / 100)}; em 100 '
                'unidades, ${money.format(profitCents * 100 / 100)}.'),
          ]),
        ),
    ]);
  }"""
if _old_pricing_getters not in s:
    raise SystemExit("Getters da precificação não localizados (1.2.1).")
s = s.replace(_old_pricing_getters, _new_pricing_getters, 1)

_old_pricing_block = r"""      _sectionTitle('Precificação inteligente'),
      const Text('Simulação gerencial. Confirme alíquotas e tratamento fiscal com seu contador.'),
      const SizedBox(height: 14),
      _numberField('Custo do produto (R\$)', cost, () => setState(() {})),
      _numberField('Despesas por unidade (R\$)', expenses, () => setState(() {})),
      _numberField('Margem desejada (%)', margin, () => setState(() {})),
      _numberField('Tributos estimados sobre venda (%)', tax, () => setState(() {})),
      const SizedBox(height: 12),
      Container(padding: const EdgeInsets.all(18), decoration: BoxDecoration(color: const Color(0xFFE5F5E9),
        borderRadius: BorderRadius.circular(18)), child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        const Text('PREÇO DE VENDA SUGERIDO', style: TextStyle(color: Color(0xFF176B37), fontWeight: FontWeight.bold)),
        const SizedBox(height: 6),
        Text(money.format(price), style: const TextStyle(fontSize: 30, fontWeight: FontWeight.bold, color: Color(0xFF176B37))),
        Text('Custo + despesas: ${money.format(n+e)} • Margem alvo: ${(m*100).toStringAsFixed(1)}%'),
      ])),"""
if _old_pricing_block not in s:
    raise SystemExit("Bloco da precificação não localizado (1.2.1).")
s = s.replace(_old_pricing_block, "      _pricingSection(),", 1)

# Versão 1.2.1 sincronizada (pubspec + rótulo exibido no app/Sobre).
s = s.replace("'1.2.0'", "'1.2.1'")
_pubspec_121 = Path("pubspec.yaml")
_p121 = _pubspec_121.read_text()
if "version: 1.2.0+11" not in _p121:
    raise SystemExit("Versão do pubspec não localizada (1.2.1).")
_pubspec_121.write_text(_p121.replace("version: 1.2.0+11", "version: 1.2.1+12", 1))

main.write_text(s)
print("Versão 1.2.1: precificação detalhada em linguagem simples aplicada.")

# Versão 1.2.2: nome aprovado pelo Adriano em 2026-12-25.
# Nome do app: "Fiado Livre". Título de loja (Play Store):
# "Fiado Livre: Vendas e Preço" (27/30 caracteres). Descrição curta
# atualizada em 2026-12-29 (59/80 caracteres), usada no diálogo Sobre:
# "Fiado, vendas do dia e preço certo, grátis até 50 clientes."
# O título de loja não entra na interface; o título interno continua
# "Fiado Livre". Package name inalterado.
_old_about_description = (
    "'Controle de fiado para comerciantes: clientes, compras, vencimentos, '\n"
    "        'cobrança pelo WhatsApp com Pix e backup dos dados.'"
)
_new_about_description = (
    "'Fiado, vendas do dia e preço certo, grátis até 50 clientes.'"
)
if _old_about_description not in s:
    raise SystemExit("Descrição do diálogo Sobre não localizada (1.2.2).")
s = s.replace(_old_about_description, _new_about_description, 1)

# Versão 1.2.2 sincronizada (pubspec + rótulo exibido no app/Sobre).
s = s.replace("'1.2.1'", "'1.2.2'")
_pubspec_122 = Path("pubspec.yaml")
_p122 = _pubspec_122.read_text()
if "version: 1.2.1+12" not in _p122:
    raise SystemExit("Versão do pubspec não localizada (1.2.2).")
_pubspec_122.write_text(_p122.replace("version: 1.2.1+12", "version: 1.2.2+13", 1))

main.write_text(s)
print("Versão 1.2.2: nome Fiado Livre aprovado e descrição curta aplicada.")

# Versão 1.2.3: corrigir Novo fiado e restaurar botões de ação visíveis.
# Causa do relato "não consigo colocar novo fiado": o botão Salvar fechava
# o diálogo mesmo com valor vazio/inválido e o salvamento era descartado
# em silêncio (value <= 0), sem nenhuma mensagem. Além disso o valor era
# lido com double.tryParse simples, que falha em "1.000,50".
# Correção: validar dentro do diálogo (sem fechar nem apagar o digitado),
# ler o valor com _parseMoneyInput (pt-BR) e confirmar com SnackBar.
_old_add_debt_dialog = r"""  final ok = await showDialog<bool>(context: context, builder: (ctx) => StatefulBuilder(builder: (ctx, set) => AlertDialog(
    title: const Text('Novo fiado'),
    content: SingleChildScrollView(child: Column(mainAxisSize: MainAxisSize.min, children: [
      DropdownButtonFormField<String>(
        value: customer,
        decoration: const InputDecoration(labelText: 'Cliente'),
        items: store.customers.map((c) => DropdownMenuItem(value: c.id, child: Text(c.name))).toList(),
        onChanged: (v) { if (v != null) set(() => customer = v); }),"""
_new_add_debt_dialog = r"""  String? formError;
  final ok = await showDialog<bool>(context: context, builder: (ctx) => StatefulBuilder(builder: (ctx, set) => AlertDialog(
    insetPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 24),
    title: const Text('Novo fiado'),
    content: SingleChildScrollView(child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.start, children: [
      const Text('Cliente', style: TextStyle(fontWeight: FontWeight.w600)),
      const SizedBox(height: 6),
      DropdownButtonFormField<String>(
        value: customer,
        isExpanded: true,
        hint: const Text('Escolha um cliente'),
        decoration: const InputDecoration(
          border: OutlineInputBorder(),
          helperText: 'Toque para escolher quem comprou fiado'),
        items: store.customers.map((c) => DropdownMenuItem(value: c.id, child: Text(c.name, overflow: TextOverflow.ellipsis))).toList(),
        onChanged: (v) { if (v != null) set(() { customer = v; formError = null; }); }),"""
if _old_add_debt_dialog not in s:
    raise SystemExit("Diálogo Novo fiado não localizado (1.2.3).")
s = s.replace(_old_add_debt_dialog, _new_add_debt_dialog, 1)

_old_amount_field = r"""      TextField(controller: amount, keyboardType: const TextInputType.numberWithOptions(decimal: true),
        decoration: const InputDecoration(labelText: 'Valor (R\$)')),"""
_new_amount_field = r"""      TextField(controller: amount, keyboardType: const TextInputType.numberWithOptions(decimal: true),
        textInputAction: TextInputAction.done,
        onChanged: (_) { if (formError != null) set(() => formError = null); },
        decoration: const InputDecoration(labelText: 'Valor (R\$)', hintText: 'Ex.: 25,00', prefixText: 'R\$ ')),
      if (formError != null) Padding(
        padding: const EdgeInsets.only(top: 10),
        child: Text(formError!, style: const TextStyle(color: Colors.red, fontWeight: FontWeight.w600))),"""
if _old_amount_field not in s:
    raise SystemExit("Campo de valor do Novo fiado não localizado (1.2.3).")
s = s.replace(_old_amount_field, _new_amount_field, 1)

_old_save_actions = r"""    actions: [TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancelar')),
      FilledButton(onPressed: customer == null ? null : () => Navigator.pop(ctx, true), child: const Text('Salvar fiado'))])));"""
_new_save_actions = r"""    actions: [TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancelar')),
      FilledButton(onPressed: () {
        final value = _parseMoneyInput(amount.text) ?? 0;
        if (customer == null) {
          set(() => formError = 'Escolha um cliente ou busque nos contatos do celular.');
          return;
        }
        if (value <= 0) {
          set(() => formError = 'Informe o valor do fiado, por exemplo 25,00.');
          return;
        }
        Navigator.pop(ctx, true);
      }, child: const Text('Salvar fiado'))])));"""
if _old_save_actions not in s:
    raise SystemExit("Botões do Novo fiado não localizados (1.2.3).")
s = s.replace(_old_save_actions, _new_save_actions, 1)

_old_save_tail = r"""  final value = double.tryParse(amount.text.replaceAll(',', '.')) ?? 0;
  if (ok == true && customer != null && value > 0) {
    store.addDebt(customer!, description.text.trim(), value, due, purchaseDate: purchaseDate);
  }"""
_new_save_tail = r"""  final value = _parseMoneyInput(amount.text) ?? 0;
  if (ok == true && customer != null && value > 0) {
    final desc = description.text.trim().isEmpty ? 'Compra' : description.text.trim();
    store.addDebt(customer!, desc, value, due, purchaseDate: purchaseDate);
    if (context.mounted) {
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(
        content: Text('Fiado de ${money.format(value)} para ${store.customerName(customer!)} salvo.')));
    }
  }"""
if _old_save_tail not in s:
    raise SystemExit("Salvamento do Novo fiado não localizado (1.2.3).")
s = s.replace(_old_save_tail, _new_save_tail, 1)

# Botão de ação compacto (ícone + rótulo curto) para os cards.
_action_helper = r'''
Widget _cardAction(IconData icon, String label, VoidCallback? onPressed, {Color? color}) {
  final c = color ?? const Color(0xFF138442);
  return Expanded(child: InkWell(
    borderRadius: BorderRadius.circular(8),
    onTap: onPressed,
    child: Padding(
      padding: const EdgeInsets.symmetric(vertical: 8, horizontal: 2),
      child: Column(mainAxisSize: MainAxisSize.min, children: [
        Icon(icon, size: 22, color: onPressed == null ? Colors.black26 : c),
        const SizedBox(height: 3),
        Text(label, maxLines: 1, softWrap: false,
            style: TextStyle(fontSize: 11.5, fontWeight: FontWeight.w600,
                color: onPressed == null ? Colors.black26 : c)),
      ]),
    ),
  ));
}

'''
if "Widget _cardAction(" not in s:
    if "class CustomersPage extends StatefulWidget {" not in s:
        raise SystemExit("CustomersPage não localizada (1.2.3).")
    s = s.replace("class CustomersPage extends StatefulWidget {",
                  _action_helper + "class CustomersPage extends StatefulWidget {", 1)

# Aba Clientes: nome + saldo em cima e fileira de ações embaixo.
_old_customer_card = r"""          return Card(color: Colors.white, child: InkWell(
            borderRadius: BorderRadius.circular(12),
            onTap: () => _openCustomerDetail(context, store, c),
            child: Padding(
              padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 14),
              child: Row(children: [
                Expanded(child: Text(c.name,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w600))),
                const SizedBox(width: 12),
                Column(crossAxisAlignment: CrossAxisAlignment.end, children: [
                  const Text('Saldo',
                      style: TextStyle(color: Colors.black54, fontSize: 12)),
                  Text(money.format(balance),
                      maxLines: 1,
                      softWrap: false,
                      style: TextStyle(
                          fontSize: 17,
                          fontWeight: FontWeight.bold,
                          color: settled ? Colors.black38 : const Color(0xFF138442))),
                ]),
              ]),
            ),
          ));"""
_new_customer_card = r"""          return Card(color: Colors.white, child: Column(children: [
            InkWell(
              borderRadius: const BorderRadius.vertical(top: Radius.circular(12)),
              onTap: () => _openCustomerDetail(context, store, c),
              child: Padding(
                padding: const EdgeInsets.fromLTRB(16, 14, 16, 6),
                child: Row(children: [
                  Expanded(child: Text(c.name,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w600))),
                  const SizedBox(width: 12),
                  Column(crossAxisAlignment: CrossAxisAlignment.end, children: [
                    const Text('Saldo',
                        style: TextStyle(color: Colors.black54, fontSize: 12)),
                    Text(money.format(balance),
                        maxLines: 1,
                        softWrap: false,
                        style: TextStyle(
                            fontSize: 17,
                            fontWeight: FontWeight.bold,
                            color: settled ? Colors.black38 : const Color(0xFF138442))),
                  ]),
                ]),
              ),
            ),
            const Divider(height: 1),
            Row(children: [
              _cardAction(Icons.chat, 'Cobrar',
                  balance > 0 ? () => _chargeCustomer(context, store, c) : null),
              _cardAction(Icons.add_card, 'Fiado',
                  () => _addDebt(context, store, initialCustomerId: c.id)),
              _cardAction(Icons.payments_outlined, 'Pagar',
                  balance > 0 ? () => _registerCustomerPayment(context, store, c) : null),
              _cardAction(Icons.edit_outlined, 'Editar',
                  () => _editCustomer(context, store, c)),
              _cardAction(Icons.delete_outline, 'Excluir',
                  () => _confirmDeleteCustomer(context, store, c, balance),
                  color: Colors.red),
            ]),
          ]));"""
if _old_customer_card not in s:
    raise SystemExit("Card de clientes não localizado (1.2.3).")
s = s.replace(_old_customer_card, _new_customer_card, 1)

# Aba Fiados: ações visíveis no card agrupado, sem depender só do menu.
_old_debt_card_tail = r"""                const PopupMenuItem(value: 'statement', child: Text('Extrato do cliente')),
              ],
            ),
          ));"""
_new_debt_card_tail = r"""                const PopupMenuItem(value: 'statement', child: Text('Extrato do cliente')),
              ],
            ),
          ), const Divider(height: 1), Row(children: [
            _cardAction(Icons.chat, 'Cobrar',
                g.balance > 0 ? () => _chargeCustomer(context, store, customer) : null),
            _cardAction(Icons.add_card, 'Fiado',
                () => _addDebt(context, store, initialCustomerId: customer.id)),
            _cardAction(Icons.payments_outlined, 'Pagar',
                g.balance > 0 ? () => _registerCustomerPayment(context, store, customer) : null),
            _cardAction(Icons.edit_outlined, 'Editar',
                () => _editCustomer(context, store, customer)),
            _cardAction(Icons.delete_outline, 'Excluir',
                () => _confirmDeleteCustomer(context, store, customer, g.balance),
                color: Colors.red),
          ])]));"""
if _old_debt_card_tail not in s:
    raise SystemExit("Card agrupado de fiados não localizado (1.2.3).")
s = s.replace(_old_debt_card_tail, _new_debt_card_tail, 1)
# O Card de fiados passa a envolver ListTile + ações numa Column.
_old_debt_card_head = "          return Card(color: Colors.white, child: ListTile("
_new_debt_card_head = "          return Card(color: Colors.white, child: Column(children: [ListTile("
if _old_debt_card_head not in s:
    raise SystemExit("Início do card de fiados não localizado (1.2.3).")
s = s.replace(_old_debt_card_head, _new_debt_card_head, 1)

# Detalhe do cliente: Editar/Excluir também como botões no corpo da tela.
_old_detail_buttons = r"""            FilledButton.icon(
              onPressed: balance > 0
                  ? () => _registerCustomerPayment(context, store, customer)
                  : null,
              icon: const Icon(Icons.payments_outlined),
              label: const Text('Registrar pagamento'),
            ),
          ]),"""
_new_detail_buttons = r"""            FilledButton.icon(
              onPressed: balance > 0
                  ? () => _registerCustomerPayment(context, store, customer)
                  : null,
              icon: const Icon(Icons.payments_outlined),
              label: const Text('Registrar pagamento'),
            ),
            OutlinedButton.icon(
              onPressed: () => _editCustomer(context, store, customer),
              icon: const Icon(Icons.edit_outlined),
              label: const Text('Editar cliente'),
            ),
            OutlinedButton.icon(
              onPressed: () async {
                await _confirmDeleteCustomer(context, store, customer, balance);
                if (!context.mounted) return;
                if (!store.customers.any((c) => c.id == customer.id)) {
                  Navigator.of(context).pop();
                }
              },
              icon: const Icon(Icons.delete_outline, color: Colors.red),
              label: const Text('Excluir cliente', style: TextStyle(color: Colors.red)),
            ),
          ]),"""
if _old_detail_buttons not in s:
    raise SystemExit("Botões do detalhe do cliente não localizados (1.2.3).")
s = s.replace(_old_detail_buttons, _new_detail_buttons, 1)

# Versão 1.2.3 sincronizada (pubspec + rótulo exibido no app/Sobre).
s = s.replace("'1.2.2'", "'1.2.3'")
_pubspec_123 = Path("pubspec.yaml")
_p123 = _pubspec_123.read_text()
if "version: 1.2.2+13" not in _p123:
    raise SystemExit("Versão do pubspec não localizada (1.2.3).")
_pubspec_123.write_text(_p123.replace("version: 1.2.2+13", "version: 1.2.3+14", 1))

main.write_text(s)
print("Versão 1.2.3: Novo fiado corrigido e botões de ação restaurados.")

# Proteção de dados (1.2.3): relato de cliente/saldo sumindo sozinho.
# Investigação: nenhuma versão recente mudou as chaves de
# shared_preferences ('customers'/'debts' desde o bootstrap) nem filtra
# clientes por saldo; exclusões exigem confirmação e excluir cliente é
# bloqueado com fiados vinculados; restore só roda com confirmação.
# Riscos reais encontrados no desenho atual: save() assíncrono sem
# serialização (saves concorrentes podem gravar fora de ordem), nenhuma
# cópia anterior dos dados, load() sem fallback se o JSON corromper e
# seed de demonstração se as listas carregarem vazias.
# Proteção aplicada: saves serializados em fila, cópia anterior
# (customers_prev/debts_prev/sales_prev) gravada antes de sobrescrever,
# load com fallback para a cópia anterior, trava contra salvar listas
# vazias por cima de dados existentes sem ação explícita e botão em
# Gestão para recuperar a cópia anterior.
_old_load = r"""  Future<void> load() async {
    prefs = await SharedPreferences.getInstance();
    final c = prefs!.getString('customers');
    final d = prefs!.getString('debts');
    if (c != null) customers.addAll((jsonDecode(c) as List).map((x) => Customer.fromJson(x)));
    if (d != null) debts.addAll((jsonDecode(d) as List).map((x) => Debt.fromJson(x)));
    final v = prefs!.getString('sales');
    if (v != null) {
      sales.addAll((jsonDecode(v) as List)
          .map((x) => SaleRecord.fromJson(Map<String, dynamic>.from(x as Map))));
    }"""
_new_load = r"""  List<T> _decodeStored<T>(String key, T Function(Map<String, dynamic>) fromJson) {
    List<T> decode(String? raw) => raw == null
        ? <T>[]
        : (jsonDecode(raw) as List)
            .map((x) => fromJson(Map<String, dynamic>.from(x as Map)))
            .toList();
    try {
      final primary = decode(prefs!.getString(key));
      if (primary.isNotEmpty) return primary;
      // Lista principal vazia mas cópia anterior com dados: recupera a
      // cópia em vez de aceitar a perda silenciosamente. Exclusões
      // explícitas atualizam a cópia junto, então não ressuscitam.
      final prev = decode(prefs!.getString('${key}_prev'));
      return prev.isNotEmpty ? prev : primary;
    } catch (_) {
      try {
        return decode(prefs!.getString('${key}_prev'));
      } catch (_) {
        return <T>[];
      }
    }
  }

  Future<void> load() async {
    prefs = await SharedPreferences.getInstance();
    customers.addAll(_decodeStored('customers', Customer.fromJson));
    debts.addAll(_decodeStored('debts', Debt.fromJson));
    sales.addAll(_decodeStored('sales', SaleRecord.fromJson));"""
if _old_load not in s:
    raise SystemExit("load() não localizado para proteção de dados (1.2.3).")
s = s.replace(_old_load, _new_load, 1)

_old_save = r"""  Future<void> save() async {
    await prefs?.setString('customers', jsonEncode(customers.map((x) => x.toJson()).toList()));
    await prefs?.setString('debts', jsonEncode(debts.map((x) => x.toJson()).toList()));
    await prefs?.setString('sales', jsonEncode(sales.map((x) => x.toJson()).toList()));
    await prefs?.setString('shopName', shopName);
    await prefs?.setString('pixKey', pixKey);
    await prefs?.setBool('remindersEnabled', remindersEnabled);
    await prefs?.setStringList('remindedKeys', remindedKeys.toList());
    if (lastBackupAt != null) {
      await prefs?.setString('lastBackupAt', lastBackupAt!.toIso8601String());
    }
    notifyListeners();
  }"""
_new_save = r"""  Future<void> _saveChain = Future<void>.value();

  // Saves serializados: um save nunca grava por cima de outro mais novo.
  // Antes de sobrescrever, guarda a cópia anterior de cada lista.
  // Sem allowEmpty, nunca apaga clientes/fiados existentes salvando
  // lista vazia; exclusões e restore passam allowEmpty explicitamente.
  Future<void> save({bool allowEmpty = false}) {
    final customersJson = jsonEncode(customers.map((x) => x.toJson()).toList());
    final debtsJson = jsonEncode(debts.map((x) => x.toJson()).toList());
    final salesJson = jsonEncode(sales.map((x) => x.toJson()).toList());
    final shop = shopName;
    final pix = pixKey;
    final reminders = remindersEnabled;
    final reminded = remindedKeys.toList();
    final backupAt = lastBackupAt;
    final customersEmpty = customers.isEmpty;
    final debtsEmpty = debts.isEmpty;
    final salesEmpty = sales.isEmpty;
    _saveChain = _saveChain.then((_) async {
      final p = prefs;
      if (p == null) return;
      Future<void> writeList(String key, String json, bool isEmpty) async {
        final current = p.getString(key);
        if (!allowEmpty && isEmpty && current != null && current != '[]') {
          return; // trava: não apagar dados existentes com lista vazia
        }
        if (current != null && current != json) {
          await p.setString('${key}_prev', current);
        }
        await p.setString(key, json);
        if (allowEmpty) await p.setString('${key}_prev', json);
      }
      await writeList('customers', customersJson, customersEmpty);
      await writeList('debts', debtsJson, debtsEmpty);
      await writeList('sales', salesJson, salesEmpty);
      await p.setString('shopName', shop);
      await p.setString('pixKey', pix);
      await p.setBool('remindersEnabled', reminders);
      await p.setStringList('remindedKeys', reminded);
      if (backupAt != null) {
        await p.setString('lastBackupAt', backupAt.toIso8601String());
      }
    });
    notifyListeners();
    return _saveChain;
  }

  // Recupera a cópia anterior automática (antes do último salvamento).
  bool restorePreviousSnapshot() {
    final prevCustomers = _decodeStored('customers_prev', Customer.fromJson);
    final prevDebts = _decodeStored('debts_prev', Debt.fromJson);
    final prevSales = _decodeStored('sales_prev', SaleRecord.fromJson);
    if (prevCustomers.isEmpty && prevDebts.isEmpty && prevSales.isEmpty) {
      return false;
    }
    customers
      ..clear()
      ..addAll(prevCustomers);
    debts
      ..clear()
      ..addAll(prevDebts);
    sales
      ..clear()
      ..addAll(prevSales);
    save(allowEmpty: true);
    return true;
  }"""
if _old_save not in s:
    raise SystemExit("save() não localizado para proteção de dados (1.2.3).")
s = s.replace(_old_save, _new_save, 1)

# Exclusões explícitas e restore podem esvaziar as listas.
s = s.replace(
    "    customers.removeWhere((c) => c.id == customerId);\n    save();\n    return true;",
    "    customers.removeWhere((c) => c.id == customerId);\n    save(allowEmpty: true);\n    return true;", 1)
s = s.replace(
    "  void deleteDebt(String debtId) {\n    debts.removeWhere((d) => d.id == debtId);\n    save();\n  }",
    "  void deleteDebt(String debtId) {\n    debts.removeWhere((d) => d.id == debtId);\n    save(allowEmpty: true);\n  }", 1)
s = s.replace(
    "  store.pixKey = (decoded['pixKey'] ?? '').toString();\n  store.save();",
    "  store.pixKey = (decoded['pixKey'] ?? '').toString();\n  store.save(allowEmpty: true);", 1)

# Botão de recuperação da cópia anterior em Gestão > Backup.
_old_backup_buttons_end = r"""          icon: const Icon(Icons.download),
          label: const Text('Restaurar backup'),
        )),
      ]),"""
_new_backup_buttons_end = r"""          icon: const Icon(Icons.download),
          label: const Text('Restaurar backup'),
        )),
      ]),
      const SizedBox(height: 10),
      OutlinedButton.icon(
        onPressed: () async {
          final ok = await showDialog<bool>(
            context: context,
            builder: (dialogContext) => AlertDialog(
              title: const Text('Recuperar dados anteriores?'),
              content: const Text(
                  'O app guarda automaticamente uma cópia dos dados de antes '
                  'do último salvamento. Recuperar substitui os dados atuais '
                  'por essa cópia. Use se algum cliente ou fiado sumiu.'),
              actions: [
                TextButton(
                    onPressed: () => Navigator.pop(dialogContext, false),
                    child: const Text('Cancelar')),
                FilledButton(
                    onPressed: () => Navigator.pop(dialogContext, true),
                    child: const Text('Recuperar')),
              ],
            ),
          );
          if (ok != true || !context.mounted) return;
          final restored = store.restorePreviousSnapshot();
          if (context.mounted) {
            ScaffoldMessenger.of(context).showSnackBar(SnackBar(
                content: Text(restored
                    ? 'Dados anteriores recuperados. Confira clientes e fiados.'
                    : 'Não há cópia anterior para recuperar.')));
          }
          if (mounted) setState(() {});
        },
        icon: const Icon(Icons.history),
        label: const Text('Recuperar dados anteriores'),
      ),"""
if _old_backup_buttons_end not in s:
    raise SystemExit("Botões de backup não localizados (1.2.3).")
s = s.replace(_old_backup_buttons_end, _new_backup_buttons_end, 1)

main.write_text(s)
print("Proteção de dados aplicada (cópia anterior, saves serializados, trava anti-apagar).")

# Versão 1.3.0: juntar as abas Clientes e Fiados numa só, a pedido do
# Adriano ("Deixar uma só"). A aba única se chama Clientes e mostra, em
# cada card, nome, saldo, status do fiado e vencimento mais próximo, com
# a fileira de ações da 1.2.3. Nenhuma mudança no formato salvo; a
# proteção de dados da 1.2.3 fica intacta.
_unified_customers_page = r'''
class CustomersPage extends StatefulWidget {
  const CustomersPage({super.key, required this.store});
  final AppStore store;
  @override
  State<CustomersPage> createState() => _CustomersPageState();
}

class _CustomersPageState extends State<CustomersPage> {
  final _search = TextEditingController();
  String _sort = 'nome';
  String _filter = 'todos';

  @override
  void dispose() {
    _search.dispose();
    super.dispose();
  }

  Widget _filterChip(String value, String label) => ChoiceChip(
        label: Text(label),
        selected: _filter == value,
        onSelected: (_) => setState(() => _filter = value),
      );

  @override
  Widget build(BuildContext context) {
    final store = widget.store;
    final query = _search.text.trim().toLowerCase();
    final groups = <_CustomerDebtGroup>[];
    for (final customer in store.customers) {
      final debts =
          store.debts.where((d) => d.customerId == customer.id).toList();
      if (query.isNotEmpty &&
          !customer.name.toLowerCase().contains(query) &&
          !customer.phone.contains(query) &&
          !debts.any((d) => d.description.toLowerCase().contains(query))) {
        continue;
      }
      final group = _CustomerDebtGroup(customer, debts);
      if (_filter == 'atrasados' && group.status != 'Vencido') continue;
      if (_filter == 'hoje' && group.status != 'Vence hoje') continue;
      if (_filter == 'quitados' && group.balance > 0) continue;
      groups.add(group);
    }
    if (_sort == 'saldo') {
      groups.sort((a, b) => b.balance.compareTo(a.balance));
    } else if (_sort == 'vencimento') {
      groups.sort((a, b) {
        final ad = a.nearestDue;
        final bd = b.nearestDue;
        if (ad == null && bd == null) {
          return a.customer.name
              .toLowerCase()
              .compareTo(b.customer.name.toLowerCase());
        }
        if (ad == null) return 1;
        if (bd == null) return -1;
        return ad.compareTo(bd);
      });
    } else {
      groups.sort((a, b) => a.customer.name
          .toLowerCase()
          .compareTo(b.customer.name.toLowerCase()));
    }
    return Column(children: [
      Padding(
          padding: const EdgeInsets.fromLTRB(12, 12, 12, 4),
          child: Row(children: [
            Expanded(
                child: TextField(
              controller: _search,
              onChanged: (_) => setState(() {}),
              decoration: InputDecoration(
                hintText: 'Buscar cliente',
                prefixIcon: const Icon(Icons.search),
                filled: true,
                fillColor: Colors.white,
                border:
                    OutlineInputBorder(borderRadius: BorderRadius.circular(12)),
              ),
            )),
            const SizedBox(width: 8),
            DropdownButton<String>(
              value: _sort,
              items: const [
                DropdownMenuItem(value: 'nome', child: Text('Nome')),
                DropdownMenuItem(value: 'saldo', child: Text('Maior saldo')),
                DropdownMenuItem(
                    value: 'vencimento', child: Text('Vencimento')),
              ],
              onChanged: (v) {
                if (v != null) setState(() => _sort = v);
              },
            ),
          ])),
      Padding(
          padding: const EdgeInsets.fromLTRB(12, 4, 12, 4),
          child: Row(children: [
            Expanded(
                child: FilledButton.icon(
              onPressed: () => _addCustomer(context, store),
              icon: const Icon(Icons.person_add),
              label: const Text('Cliente'),
            )),
            const SizedBox(width: 10),
            Expanded(
                child: FilledButton.icon(
              onPressed: () => _addDebt(context, store),
              icon: const Icon(Icons.add_card),
              label: const Text('Novo fiado'),
            )),
          ])),
      Padding(
          padding: const EdgeInsets.fromLTRB(12, 2, 12, 4),
          child: SingleChildScrollView(
            scrollDirection: Axis.horizontal,
            child: Row(children: [
              _filterChip('todos', 'Todos'),
              const SizedBox(width: 8),
              _filterChip('atrasados', 'Atrasados'),
              const SizedBox(width: 8),
              _filterChip('hoje', 'Vence hoje'),
              const SizedBox(width: 8),
              _filterChip('quitados', 'Quitados'),
            ]),
          )),
      Expanded(
          child: groups.isEmpty
              ? Center(
                  child: Text(store.customers.isEmpty
                      ? 'Nenhum cliente cadastrado. Toque em Cliente para começar.'
                      : 'Nenhum cliente nesse filtro ou busca.'))
              : ListView(
                  padding: const EdgeInsets.all(12),
                  children: groups.map((g) {
                    final c = g.customer;
                    final balance = g.balance;
                    final settled = balance <= 0;
                    final status = g.status;
                    final statusLabel =
                        status == 'Vencido' ? 'Atrasado' : status;
                    final color = status == 'Vencido'
                        ? Colors.red
                        : (status == 'Vence hoje' ||
                                status == 'Perto de vencer')
                            ? Colors.orange
                            : status == 'Quitado'
                                ? Colors.grey
                                : Colors.green;
                    final statusLine = settled
                        ? (g.debts.isEmpty ? 'Sem fiados' : 'Quitado')
                        : '$statusLabel'
                            '${g.nearestDue == null ? '' : ' • Vence ${dates.format(g.nearestDue!)}'}';
                    return Card(
                        color: Colors.white,
                        child: Column(children: [
                          InkWell(
                            borderRadius: const BorderRadius.vertical(
                                top: Radius.circular(12)),
                            onTap: () =>
                                _openCustomerDetail(context, store, c),
                            child: Padding(
                              padding:
                                  const EdgeInsets.fromLTRB(16, 14, 16, 8),
                              child: Row(children: [
                                Expanded(
                                    child: Column(
                                        crossAxisAlignment:
                                            CrossAxisAlignment.start,
                                        children: [
                                      Text(c.name,
                                          maxLines: 1,
                                          overflow: TextOverflow.ellipsis,
                                          style: const TextStyle(
                                              fontSize: 17,
                                              fontWeight: FontWeight.w600)),
                                      const SizedBox(height: 3),
                                      Row(children: [
                                        Icon(Icons.circle,
                                            size: 9, color: color),
                                        const SizedBox(width: 5),
                                        Expanded(
                                            child: Text(statusLine,
                                                maxLines: 1,
                                                overflow:
                                                    TextOverflow.ellipsis,
                                                style: TextStyle(
                                                    fontSize: 13,
                                                    fontWeight:
                                                        FontWeight.w600,
                                                    color: color))),
                                      ]),
                                    ])),
                                const SizedBox(width: 12),
                                Column(
                                    crossAxisAlignment: CrossAxisAlignment.end,
                                    children: [
                                      const Text('Saldo',
                                          style: TextStyle(
                                              color: Colors.black54,
                                              fontSize: 12)),
                                      Text(money.format(balance),
                                          maxLines: 1,
                                          softWrap: false,
                                          style: TextStyle(
                                              fontSize: 17,
                                              fontWeight: FontWeight.bold,
                                              color: settled
                                                  ? Colors.black38
                                                  : const Color(0xFF138442))),
                                    ]),
                              ]),
                            ),
                          ),
                          const Divider(height: 1),
                          Row(children: [
                            _cardAction(
                                Icons.chat,
                                'Cobrar',
                                balance > 0
                                    ? () => _chargeCustomer(context, store, c)
                                    : null),
                            _cardAction(
                                Icons.add_card,
                                'Fiado',
                                () => _addDebt(context, store,
                                    initialCustomerId: c.id)),
                            _cardAction(
                                Icons.payments_outlined,
                                'Pagar',
                                balance > 0
                                    ? () => _registerCustomerPayment(
                                        context, store, c)
                                    : null),
                            _cardAction(Icons.edit_outlined, 'Editar',
                                () => _editCustomer(context, store, c)),
                            _cardAction(
                                Icons.delete_outline,
                                'Excluir',
                                () => _confirmDeleteCustomer(
                                    context, store, c, balance),
                                color: Colors.red),
                          ]),
                        ]));
                  }).toList())),
    ]);
  }
}

'''
s, _count = re.subn(
    r'class CustomersPage extends StatefulWidget \{.*?(?=\nFuture<void> _confirmDeleteCustomer\()',
    lambda _m: _unified_customers_page,
    s, count=1, flags=re.S)
if _count != 1:
    raise SystemExit("CustomersPage não localizada (1.3.0).")

# Remove a aba Fiados: a página dela sai e a aba única assume.
s, _count = re.subn(
    r'class DebtsPage extends StatefulWidget \{.*?(?=\nFuture<void> _confirmDeleteDebt\()',
    '',
    s, count=1, flags=re.S)
if _count != 1:
    raise SystemExit("DebtsPage não localizada (1.3.0).")

_nav_patches_130 = [
    ("        CustomersPage(store: widget.store),\n        DebtsPage(store: widget.store),\n",
     "        CustomersPage(store: widget.store),\n"),
    ("            NavigationDestination(icon: Icon(Icons.people_outline), label: 'Clientes'),\n"
     "            NavigationDestination(icon: Icon(Icons.receipt_long_outlined), label: 'Fiados'),\n",
     "            NavigationDestination(icon: Icon(Icons.people_outline), label: 'Clientes'),\n"),
    ("""        floatingActionButton: index == 1
          ? FloatingActionButton.extended(onPressed: () => _addSale(context, widget.store),
              icon: const Icon(Icons.add), label: const Text('Venda'))
          : index == 2
          ? FloatingActionButton.extended(onPressed: () => _addCustomer(context, widget.store),
              icon: const Icon(Icons.person_add), label: const Text('Cliente'))
          : index == 3
          ? FloatingActionButton.extended(onPressed: () => _addDebt(context, widget.store),
              icon: const Icon(Icons.add), label: const Text('Novo fiado'))
          : null,""",
     """        floatingActionButton: index == 1
          ? FloatingActionButton.extended(onPressed: () => _addSale(context, widget.store),
              icon: const Icon(Icons.add), label: const Text('Venda'))
          : null,"""),
    ("          onTap: () => onNavigate(4),",
     "          onTap: () => onNavigate(3),"),
    ("_actionTile(context, Icons.add_card, 'Lançar novo fiado', 'Registre uma venda e vencimento', () => onNavigate(3)),",
     "_actionTile(context, Icons.add_card, 'Lançar novo fiado', 'Registre uma venda e vencimento', () => onNavigate(2)),"),
    ("_actionTile(context, Icons.backup_outlined, 'Backup e configurações', 'Chave Pix, backup e atualização', () => onNavigate(4)),",
     "_actionTile(context, Icons.backup_outlined, 'Backup e configurações', 'Chave Pix, backup e atualização', () => onNavigate(3)),"),
]
for _old, _new in _nav_patches_130:
    if _old not in s:
        raise SystemExit(f"Navegação não localizada (1.3.0): {_old[:60]}")
    s = s.replace(_old, _new, 1)

if "DebtsPage" in s or "label: 'Fiados'" in s or "onNavigate(4)" in s:
    raise SystemExit("Restou referência à aba Fiados ou índice antigo (1.3.0).")

# Versão 1.3.0 sincronizada (pubspec + rótulo exibido no app/Sobre).
s = s.replace("'1.2.3'", "'1.3.0'")
_pubspec_130 = Path("pubspec.yaml")
_p130 = _pubspec_130.read_text()
if "version: 1.2.3+14" not in _p130:
    raise SystemExit("Versão do pubspec não localizada (1.3.0).")
_pubspec_130.write_text(_p130.replace("version: 1.2.3+14", "version: 1.3.0+15", 1))

main.write_text(s)
print("Versão 1.3.0: abas Clientes e Fiados juntadas numa só.")

# ---------------------------------------------------------------------------
# Versão 1.3.1: chave Pix editável e visível na tela.
# Pedido do Adriano: a mensagem de cobrança saiu sem a chave ("Segue pix
# para pagamento" e nada depois) e ele perguntou se dá para deixar a opção
# na tela, editável, porque cada pessoa que baixar o app coloca a própria
# chave. A chave já existia desde a 1.1.0 (campo "Chave Pix para receber"
# em Gestão, salva em shared_preferences na chave 'pixKey', incluída no
# backup e na cobrança/extrato quando preenchida), mas ficava discreta no
# meio das configurações e a cobrança não pedia a chave quando estava
# vazia. Agora: card "Minha chave Pix" no topo da Gestão, cobrança pede a
# chave na hora se estiver vazia (salva para as próximas, sem bloquear o
# envio sem Pix), formato "Segue Pix para pagamento: <chave>" na cobrança
# e no extrato, chave no recibo quando resta saldo, e restaurar backup
# antigo sem o campo não apaga a chave já cadastrada.
# ---------------------------------------------------------------------------

# Ajudante de aviso (não bloqueia): chave que parece incompleta.
_pix_helper_131 = r'''
/// Aviso suave, sem bloquear: true se a chave não parece CPF/CNPJ,
/// telefone, e-mail nem chave aleatória completa.
bool _pixKeyLooksIncomplete(String raw) {
  final key = raw.trim();
  if (key.isEmpty) return false;
  if (key.contains('@')) return !key.contains('.');
  final digits = key.replaceAll(RegExp(r'[^0-9]'), '');
  final compact = key.replaceAll(RegExp(r'[\s.\-/()+]'), '');
  if (digits.length == compact.length) {
    return !(digits.length == 11 ||
        digits.length == 12 ||
        digits.length == 13 ||
        digits.length == 14);
  }
  return key.length < 32;
}

'''
if "String _chargeMessage(AppStore store, Customer customer, {Debt? debt}) {" not in s:
    raise SystemExit("Mensagem de cobrança não localizada (1.3.1).")
s = s.replace(
    "String _chargeMessage(AppStore store, Customer customer, {Debt? debt}) {",
    _pix_helper_131 + "String _chargeMessage(AppStore store, Customer customer, {Debt? debt}) {",
    1,
)

# Cobrança e extrato no formato pedido: "Segue Pix para pagamento: <chave>".
_pix_message_patches_131 = [
    (
        """  if (store.pixKey.trim().isNotEmpty) {
    buffer
      ..writeln('Se puder pagar pelo Pix, a chave é:')
      ..writeln(store.pixKey.trim());
  }""",
        """  if (store.pixKey.trim().isNotEmpty) {
    buffer.writeln('Segue Pix para pagamento: ${store.pixKey.trim()}');
  }""",
    ),
    (
        "    buffer.writeln('Chave Pix para pagamento: ${store.pixKey.trim()}');",
        "    buffer.writeln('Segue Pix para pagamento: ${store.pixKey.trim()}');",
    ),
]
for _old, _new in _pix_message_patches_131:
    if _old not in s:
        raise SystemExit(f"Texto Pix da mensagem não localizado (1.3.1): {_old[:60]}")
    s = s.replace(_old, _new, 1)

# Recibos: chave Pix quando ainda resta saldo para pagar.
_receipt_patches_131 = [
    (
        """    ..writeln('Saldo total em aberto: ${money.format(_customerBalance(store, customer.id))}.')
    ..writeln('Obrigado!');""",
        """    ..writeln('Saldo total em aberto: ${money.format(_customerBalance(store, customer.id))}.');
  if (_customerBalance(store, customer.id) > 0 && store.pixKey.trim().isNotEmpty) {
    buffer.writeln('Segue Pix para pagamento do saldo restante: ${store.pixKey.trim()}');
  }
  buffer.writeln('Obrigado!');""",
    ),
    (
        """    ..writeln(total > 0
        ? 'Saldo total em aberto: ${money.format(total)}.'
        : 'Conta quitada. Saldo em aberto: ${money.format(0)}.')
    ..writeln('Obrigado!');""",
        """    ..writeln(total > 0
        ? 'Saldo total em aberto: ${money.format(total)}.'
        : 'Conta quitada. Saldo em aberto: ${money.format(0)}.');
  if (total > 0 && store.pixKey.trim().isNotEmpty) {
    buffer.writeln('Segue Pix para pagamento do saldo restante: ${store.pixKey.trim()}');
  }
  buffer.writeln('Obrigado!');""",
    ),
]
for _old, _new in _receipt_patches_131:
    if _old not in s:
        raise SystemExit(f"Recibo não localizado (1.3.1): {_old[:60]}")
    s = s.replace(_old, _new, 1)

# Cobrar sem chave cadastrada: pede a chave ali mesmo, editável, salva
# para as próximas e não bloqueia quem preferir enviar sem Pix.
_ask_pix_131 = r'''
/// Pede a chave Pix na hora da cobrança quando ainda não há nenhuma
/// salva. Retorna a chave digitada, '' para enviar sem Pix ou null se
/// a pessoa cancelar a cobrança.
Future<String?> _askPixKey(BuildContext context, AppStore store) async {
  final controller = TextEditingController(text: store.pixKey);
  return showDialog<String>(
    context: context,
    builder: (ctx) => StatefulBuilder(
      builder: (ctx, set) => AlertDialog(
        title: const Text('Sua chave Pix'),
        content: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const Text('Você ainda não cadastrou sua chave Pix. Coloque '
                  'aqui que ela entra na mensagem de cobrança e fica salva '
                  'para as próximas.'),
              const SizedBox(height: 12),
              TextField(
                controller: controller,
                autofocus: true,
                onChanged: (_) => set(() {}),
                decoration: InputDecoration(
                  labelText: 'Minha chave Pix',
                  hintText: 'CPF, CNPJ, telefone, e-mail ou chave aleatória',
                  border: OutlineInputBorder(
                      borderRadius: BorderRadius.circular(12)),
                ),
              ),
              if (_pixKeyLooksIncomplete(controller.text))
                const Padding(
                  padding: EdgeInsets.only(top: 8),
                  child: Text(
                      'Confira a chave: ela parece incompleta. '
                      'Você pode salvar mesmo assim.',
                      style: TextStyle(color: Colors.deepOrange)),
                ),
            ],
          ),
        ),
        actions: [
          TextButton(
              onPressed: () => Navigator.pop(ctx),
              child: const Text('Cancelar')),
          TextButton(
              onPressed: () => Navigator.pop(ctx, ''),
              child: const Text('Enviar sem Pix')),
          FilledButton(
              onPressed: controller.text.trim().isEmpty
                  ? null
                  : () => Navigator.pop(ctx, controller.text.trim()),
              child: const Text('Salvar e cobrar')),
        ],
      ),
    ),
  );
}

'''
_old_charge_head_131 = """Future<void> _chargeCustomer(BuildContext context, AppStore store, Customer customer, {Debt? debt}) async {
  final message = _chargeMessage(store, customer, debt: debt);"""
_new_charge_head_131 = _ask_pix_131 + """Future<void> _chargeCustomer(BuildContext context, AppStore store, Customer customer, {Debt? debt}) async {
  if (store.pixKey.trim().isEmpty) {
    final key = await _askPixKey(context, store);
    if (key == null || !context.mounted) return;
    if (key.isNotEmpty) {
      store.pixKey = key;
      await store.save();
      if (!context.mounted) return;
    }
  }
  final message = _chargeMessage(store, customer, debt: debt);"""
if _old_charge_head_131 not in s:
    raise SystemExit("Função de cobrança não localizada (1.3.1).")
s = s.replace(_old_charge_head_131, _new_charge_head_131, 1)

# Gestão: card "Minha chave Pix" no topo, editável e com confirmação.
_old_settings_131 = """      const Text('Configurações da loja', style: TextStyle(fontSize: 21, fontWeight: FontWeight.bold)),
      const Text('Usadas nas cobranças pelo WhatsApp, extratos e recibos.'),
      const SizedBox(height: 14),
      TextField(
        controller: shopName,
        decoration: InputDecoration(
          labelText: 'Nome da loja / comerciante',
          filled: true, fillColor: Colors.white,
          border: OutlineInputBorder(borderRadius: BorderRadius.circular(12)),
        ),
      ),
      const SizedBox(height: 10),
      TextField(
        controller: pixKey,
        decoration: InputDecoration(
          labelText: 'Chave Pix para receber',
          hintText: 'CPF, telefone, e-mail ou chave aleatória',
          filled: true, fillColor: Colors.white,
          border: OutlineInputBorder(borderRadius: BorderRadius.circular(12)),
        ),
      ),
      const SizedBox(height: 10),
      FilledButton.icon(
        onPressed: () async {
          store.shopName = shopName.text.trim();
          store.pixKey = pixKey.text.trim();
          await store.save();
          if (context.mounted) {
            ScaffoldMessenger.of(context).showSnackBar(
              const SnackBar(content: Text('Configurações salvas.')));
          }
        },
        icon: const Icon(Icons.save),
        label: const Text('Salvar configurações'),
      ),"""
_new_settings_131 = """      Card(
        color: const Color(0xFFE5F5E9),
        margin: EdgeInsets.zero,
        child: Padding(
          padding: const EdgeInsets.all(14),
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            const Row(children: [
              Icon(Icons.pix, color: Color(0xFF176B37)),
              SizedBox(width: 8),
              Text('Minha chave Pix',
                  style: TextStyle(fontSize: 19, fontWeight: FontWeight.bold)),
            ]),
            const SizedBox(height: 6),
            const Text('Cadastre a sua chave Pix. Ela entra sozinha na '
                'mensagem de cobrança do WhatsApp e no extrato, para o '
                'cliente pagar você.'),
            const SizedBox(height: 12),
            TextField(
              controller: pixKey,
              onChanged: (_) => setState(() {}),
              decoration: InputDecoration(
                labelText: 'Minha chave Pix',
                hintText: 'CPF, CNPJ, telefone, e-mail ou chave aleatória',
                filled: true, fillColor: Colors.white,
                border: OutlineInputBorder(borderRadius: BorderRadius.circular(12)),
              ),
            ),
            if (_pixKeyLooksIncomplete(pixKey.text))
              const Padding(
                padding: EdgeInsets.only(top: 8),
                child: Text('Confira a chave: ela parece incompleta. '
                    'Você pode salvar mesmo assim.',
                    style: TextStyle(color: Colors.deepOrange)),
              ),
            const SizedBox(height: 10),
            FilledButton.icon(
              onPressed: () async {
                store.pixKey = pixKey.text.trim();
                store.shopName = shopName.text.trim();
                await store.save();
                if (context.mounted) {
                  ScaffoldMessenger.of(context).showSnackBar(SnackBar(
                      content: Text(store.pixKey.isEmpty
                          ? 'Chave Pix apagada. A cobrança vai pedir a chave de novo.'
                          : 'Chave Pix salva. Ela já entra nas próximas cobranças.')));
                }
              },
              icon: const Icon(Icons.save),
              label: const Text('Salvar chave Pix'),
            ),
          ]),
        ),
      ),
      _sectionTitle('Configurações da loja'),
      const Text('Nome usado nas cobranças pelo WhatsApp, extratos e recibos.'),
      const SizedBox(height: 14),
      TextField(
        controller: shopName,
        decoration: InputDecoration(
          labelText: 'Nome da loja / comerciante',
          filled: true, fillColor: Colors.white,
          border: OutlineInputBorder(borderRadius: BorderRadius.circular(12)),
        ),
      ),
      const SizedBox(height: 10),
      FilledButton.icon(
        onPressed: () async {
          store.shopName = shopName.text.trim();
          store.pixKey = pixKey.text.trim();
          await store.save();
          if (context.mounted) {
            ScaffoldMessenger.of(context).showSnackBar(
              const SnackBar(content: Text('Configurações salvas.')));
          }
        },
        icon: const Icon(Icons.save),
        label: const Text('Salvar configurações'),
      ),"""
if _old_settings_131 not in s:
    raise SystemExit("Configurações da Gestão não localizadas (1.3.1).")
s = s.replace(_old_settings_131, _new_settings_131, 1)

# Backup antigo sem chave Pix (ou sem nome da loja) restaura normalmente
# e não apaga o que já está cadastrado no aparelho.
_old_restore_131 = """  store.shopName = (decoded['shopName'] ?? '').toString();
  store.pixKey = (decoded['pixKey'] ?? '').toString();"""
_new_restore_131 = """  if (decoded.containsKey('shopName')) {
    store.shopName = (decoded['shopName'] ?? '').toString();
  }
  if (decoded.containsKey('pixKey')) {
    store.pixKey = (decoded['pixKey'] ?? '').toString();
  }"""
if _old_restore_131 not in s:
    raise SystemExit("Restauração de backup não localizada (1.3.1).")
s = s.replace(_old_restore_131, _new_restore_131, 1)

# Versão 1.3.1 sincronizada (pubspec + rótulo exibido no app/Sobre).
if "'1.3.0'" not in s:
    raise SystemExit("Rótulo de versão não localizado (1.3.1).")
s = s.replace("'1.3.0'", "'1.3.1'")
_pubspec_131 = Path("pubspec.yaml")
_p131 = _pubspec_131.read_text()
if "version: 1.3.0+15" not in _p131:
    raise SystemExit("Versão do pubspec não localizada (1.3.1).")
_pubspec_131.write_text(_p131.replace("version: 1.3.0+15", "version: 1.3.1+16", 1))

main.write_text(s)
print("Versão 1.3.1: chave Pix editável na tela aplicada.")

# ---------------------------------------------------------------------------
# Versão 1.4.0: cinco pedidos do Adriano com fotos do app.
# 1) Excluir cliente sempre possível (demonstração/teste e novos, mesmo
#    com fiados quitados ou saldo em aberto), com confirmação clara e a
#    cópia anterior preservada para o "Recuperar dados anteriores";
#    cliente de demonstração não volta depois de excluído. Botão
#    "Compartilhar o app" em Gestão (não existia; compartilhar dava erro
#    para ele), com link de download e cópia de reserva se falhar.
# 2) Nome do estabelecimento editável junto da chave Pix em Gestão; na
#    primeira cobrança sem nome/Pix, o diálogo pede os dois uma vez.
#    A mensagem identifica quem envia (assinatura "— <nome>").
# 3) Resumo financeiro sai da Gestão e vai para a Início, mesmo conteúdo.
# 4) "Enviar relatório" no detalhe do cliente: compras e pagamentos em
#    ordem de data, totais, saldo que ainda deve, vencimento e Pix.
# 5) Cards da Início clicáveis: Vencidos/Perto de vencer abrem Clientes
#    já filtrado, Já recebido abre a lista de pagamentos, Clientes e
#    Contas a receber abrem a aba Clientes.
# ---------------------------------------------------------------------------

def _rep140(old, new, label):
    global s
    if old not in s:
        raise SystemExit(f"Trecho não localizado (1.4.0): {label}")
    s = s.replace(old, new, 1)

# --- 1a. Cópia anterior de verdade: lista vazia explícita (exclusão) é
# respeitada na abertura, sem ressuscitar; a cópia anterior guarda o
# estado de antes da exclusão para o "Recuperar dados anteriores".
_rep140(
    """    try {
      final primary = decode(prefs!.getString(key));
      if (primary.isNotEmpty) return primary;
      // Lista principal vazia mas cópia anterior com dados: recupera a
      // cópia em vez de aceitar a perda silenciosamente. Exclusões
      // explícitas atualizam a cópia junto, então não ressuscitam.
      final prev = decode(prefs!.getString('${key}_prev'));
      return prev.isNotEmpty ? prev : primary;
    } catch (_) {""",
    """    final raw = prefs!.getString(key);
    if (raw == null) {
      // Sem lista principal (nunca salvou ou sumiu): usa a cópia anterior.
      try {
        return decode(prefs!.getString('${key}_prev'));
      } catch (_) {
        return <T>[];
      }
    }
    try {
      // Lista principal presente é a verdade, inclusive vazia: excluir
      // todos os clientes é ação explícita e não pode ressuscitar da
      // cópia anterior. A trava do save() já impede apagar sem querer.
      return decode(raw);
    } catch (_) {""",
    "leitura com cópia anterior",
)
_rep140(
    """        await p.setString(key, json);
        if (allowEmpty) await p.setString('${key}_prev', json);""",
    """        await p.setString(key, json);
        // A cópia anterior fica com o estado de antes deste salvamento,
        // inclusive em exclusões e restaurações, para o botão
        // "Recuperar dados anteriores" conseguir voltar atrás.""",
    "cópia anterior na exclusão",
)
# Cliente de demonstração só na primeira abertura de verdade; depois de
# excluído, não volta.
_rep140(
    "    if (customers.isEmpty && debts.isEmpty) {",
    "    if (customers.isEmpty && debts.isEmpty &&\n"
    "        !prefs!.containsKey('customers')) {",
    "demonstração só na primeira abertura",
)
# Excluir cliente apaga junto os fiados dele (a confirmação avisa).
_rep140(
    """  bool deleteCustomer(String customerId) {
    if (debts.any((d) => d.customerId == customerId)) return false;
    customers.removeWhere((c) => c.id == customerId);
    save(allowEmpty: true);
    return true;
  }""",
    """  bool deleteCustomer(String customerId) {
    customers.removeWhere((c) => c.id == customerId);
    debts.removeWhere((d) => d.customerId == customerId);
    save(allowEmpty: true);
    return true;
  }""",
    "excluir cliente com fiados",
)
_rep140(
    """  void deleteSale(SaleRecord sale) {
    sales.remove(sale);
    save();
  }""",
    """  void deleteSale(SaleRecord sale) {
    sales.remove(sale);
    save(allowEmpty: true);
  }""",
    "excluir última venda",
)
_rep140(
    r'''Future<void> _confirmDeleteCustomer(BuildContext context, AppStore store, Customer customer, double balance) async {
  final linkedDebts = store.debts.where((d) => d.customerId == customer.id).length;
  final canDelete = linkedDebts == 0;
  final ok = await showDialog<bool>(context: context, builder: (dialogContext) => AlertDialog(
    title: Text(canDelete ? 'Excluir cliente?' : 'Cliente possui fiados'),
    content: Text(canDelete
      ? 'Deseja excluir ${customer.name}? Não será possível desfazer.'
      : 'Não é possível excluir ${customer.name} porque existem ${linkedDebts} fiado(s) vinculado(s), com saldo de ${money.format(balance)}. Exclua ou quite os fiados individualmente para preservar o histórico financeiro.'),
    actions: [
      TextButton(onPressed: () => Navigator.pop(dialogContext, false), child: Text(canDelete ? 'Cancelar' : 'Fechar')),
      if (canDelete) FilledButton.tonal(
        style: FilledButton.styleFrom(foregroundColor: Colors.red),
        onPressed: () => Navigator.pop(dialogContext, true),
        child: const Text('Excluir cliente'),
      ),
    ],
  ));
  if (ok == true) {
    final deleted = store.deleteCustomer(customer.id);
    if (context.mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(
      content: Text(deleted
        ? 'Cliente excluído. O histórico financeiro foi preservado.'
        : 'Não é possível excluir: este cliente possui fiados vinculados. O histórico foi preservado.'),
    ));
  }
}''',
    r'''Future<void> _confirmDeleteCustomer(BuildContext context, AppStore store, Customer customer, double balance) async {
  final linkedDebts = store.debts.where((d) => d.customerId == customer.id).length;
  final String message;
  if (balance > 0) {
    message = 'Excluir ${customer.name} apaga também os $linkedDebts fiado(s) '
        'dele, com saldo em aberto de ${money.format(balance)}. '
        'Esse valor sai das suas contas a receber e o histórico some.\n\n'
        'Se foi engano, dá para voltar em Gestão > Recuperar dados '
        'anteriores logo depois de excluir.';
  } else if (linkedDebts > 0) {
    message = 'Deseja excluir ${customer.name}? Os $linkedDebts fiado(s) '
        'já quitado(s) dele serão apagados junto, com o histórico de '
        'compras e pagamentos.';
  } else {
    message = 'Deseja excluir ${customer.name}?';
  }
  final ok = await showDialog<bool>(context: context, builder: (dialogContext) => AlertDialog(
    title: Text(balance > 0 ? 'Excluir cliente e fiados?' : 'Excluir cliente?'),
    content: Text(message),
    actions: [
      TextButton(onPressed: () => Navigator.pop(dialogContext, false),
          child: const Text('Cancelar')),
      FilledButton.tonal(
        style: FilledButton.styleFrom(foregroundColor: Colors.red),
        onPressed: () => Navigator.pop(dialogContext, true),
        child: Text(balance > 0 ? 'Excluir tudo' : 'Excluir cliente'),
      ),
    ],
  ));
  if (ok == true) {
    store.deleteCustomer(customer.id);
    if (context.mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(
      content: Text('${customer.name} excluído. Se foi engano, use '
          'Gestão > Recuperar dados anteriores.'),
    ));
  }
}''',
    "confirmação de exclusão de cliente",
)

# --- 2a. Flag "já perguntou nome/Pix na cobrança" (pergunta uma vez só).
_rep140(
    "  bool remindersEnabled = true;",
    "  bool remindersEnabled = true;\n  bool chargeSetupAsked = false;",
    "flag nome/Pix",
)
_rep140(
    "    remindersEnabled = prefs!.getBool('remindersEnabled') ?? true;",
    "    remindersEnabled = prefs!.getBool('remindersEnabled') ?? true;\n"
    "    chargeSetupAsked = prefs!.getBool('chargeSetupAsked') ?? false;",
    "leitura flag nome/Pix",
)
_rep140(
    "    final reminders = remindersEnabled;",
    "    final reminders = remindersEnabled;\n    final chargeAsked = chargeSetupAsked;",
    "snapshot flag nome/Pix",
)
_rep140(
    "      await p.setBool('remindersEnabled', reminders);",
    "      await p.setBool('remindersEnabled', reminders);\n"
    "      await p.setBool('chargeSetupAsked', chargeAsked);",
    "gravação flag nome/Pix",
)

# --- 5a. Navegação da Início para Clientes já filtrado.
_rep140(
    """class _HomePageState extends State<HomePage> {
  int index = 0;""",
    """class _HomePageState extends State<HomePage> {
  int index = 0;
  String customersFilter = 'todos';""",
    "filtro vindo da Início",
)
_rep140(
    """        DashboardPage(store: widget.store, onNavigate: (i) => setState(() => index = i)),
        SalesPage(store: widget.store),
        CustomersPage(store: widget.store),""",
    """        DashboardPage(store: widget.store,
            onNavigate: (i) => setState(() => index = i),
            onOpenCustomers: (filter) => setState(() {
                  customersFilter = filter;
                  index = 2;
                })),
        SalesPage(store: widget.store),
        CustomersPage(
            key: ValueKey(customersFilter),
            store: widget.store,
            initialFilter: customersFilter),""",
    "páginas com filtro",
)
_rep140(
    "bottomNavigationBar: NavigationBar(selectedIndex: index, onDestinationSelected: (v) => setState(() => index = v),",
    "bottomNavigationBar: NavigationBar(selectedIndex: index, onDestinationSelected: (v) => setState(() {\n"
    "              index = v;\n"
    "              if (v == 2) customersFilter = 'todos';\n"
    "            }),",
    "aba Clientes sem filtro preso",
)
_rep140(
    """class DashboardPage extends StatelessWidget {
  const DashboardPage({super.key, required this.store, required this.onNavigate});
  final AppStore store;
  final ValueChanged<int> onNavigate;""",
    """class DashboardPage extends StatelessWidget {
  const DashboardPage(
      {super.key,
      required this.store,
      required this.onNavigate,
      required this.onOpenCustomers});
  final AppStore store;
  final ValueChanged<int> onNavigate;
  final ValueChanged<String> onOpenCustomers;""",
    "Dashboard recebe abertura filtrada",
)
# Contas a receber clicável.
_rep140(
    """    return ListView(padding: const EdgeInsets.all(16), children: [
      Container(padding: const EdgeInsets.all(20), decoration: BoxDecoration(""",
    """    return ListView(padding: const EdgeInsets.all(16), children: [
      InkWell(
        borderRadius: BorderRadius.circular(22),
        onTap: () => onOpenCustomers('todos'),
        child: Container(padding: const EdgeInsets.all(20), decoration: BoxDecoration(""",
    "contas a receber clicável (abre)",
)
_rep140(
    """          Text('${store.debts.length} lançamentos • ${store.customers.length} clientes',
            style: const TextStyle(color: Colors.white)),
        ])),""",
    """          Text('${store.debts.length} lançamentos • ${store.customers.length} clientes',
            style: const TextStyle(color: Colors.white)),
        ]))),""",
    "contas a receber clicável (fecha)",
)
# Cards de métrica clicáveis + resumo financeiro na Início (item 3).
_rep140(
    """      Row(children: [
        Expanded(child: _metric('Vencidos', store.overdue, Colors.red, Icons.warning_amber)),
        const SizedBox(width: 10),
        Expanded(child: _metric('Perto de vencer', store.nearDue, Colors.orange, Icons.event)),
      ]),
      const SizedBox(height: 10),
      Row(children: [
        Expanded(child: _metric('Já recebido', store.received, Colors.green, Icons.check_circle_outline)),
        const SizedBox(width: 10),
        Expanded(child: _metric('Clientes', store.customers.length.toDouble(), Colors.blue, Icons.people_outline, numeric: false)),
      ]),
      const SizedBox(height: 22),""",
    """      Row(children: [
        Expanded(child: _metric('Vencidos', store.overdue, Colors.red,
            Icons.warning_amber,
            onTap: () => onOpenCustomers('atrasados'))),
        const SizedBox(width: 10),
        Expanded(child: _metric('Perto de vencer', store.nearDue,
            Colors.orange, Icons.event,
            onTap: () => onOpenCustomers('perto'))),
      ]),
      const SizedBox(height: 10),
      Row(children: [
        Expanded(child: _metric('Já recebido', store.received, Colors.green,
            Icons.check_circle_outline,
            onTap: () => Navigator.of(context).push(MaterialPageRoute(
                builder: (_) => PaymentsPage(store: store))))),
        const SizedBox(width: 10),
        Expanded(child: _metric('Clientes',
            store.customers.length.toDouble(), Colors.blue,
            Icons.people_outline,
            numeric: false, onTap: () => onOpenCustomers('todos'))),
      ]),
      const SizedBox(height: 22),
      const Text('Resumo financeiro',
          style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold)),
      const SizedBox(height: 10),
      Card(color: Colors.white, child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
        child: Column(children: [
          _dreRow('Vendas lançadas (fiados)',
              store.debts.fold(0.0, (s, d) => s + d.amount)),
          _dreRow('Pagamentos recebidos', store.received),
          _dreRow('Contas ainda a receber', store.totalReceivable),
          _dreRow('Valores vencidos', store.overdue),
        ]),
      )),
      const SizedBox(height: 8),
      const Text(
          'Esta é uma visão inicial de contas a receber, não uma DRE contábil completa.',
          style: TextStyle(fontSize: 12, color: Colors.black54)),
      const SizedBox(height: 22),""",
    "cards clicáveis e resumo na Início",
)
_rep140(
    r'''Widget _metric(String label, double value, Color color, IconData icon, {bool numeric = true}) =>
  Container(padding: const EdgeInsets.all(14), decoration: BoxDecoration(color: Colors.white,
    borderRadius: BorderRadius.circular(16), border: Border.all(color: Colors.black12)),
    child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Icon(icon, color: color), const SizedBox(height: 8),
      Text(numeric ? money.format(value) : value.toInt().toString(),
        style: const TextStyle(fontSize: 19, fontWeight: FontWeight.bold)),
      Text(label, style: const TextStyle(color: Colors.black54, fontSize: 12)),
    ]));''',
    r'''Widget _metric(String label, double value, Color color, IconData icon,
        {bool numeric = true, VoidCallback? onTap}) =>
    Material(
      color: Colors.white,
      borderRadius: BorderRadius.circular(16),
      child: InkWell(
        borderRadius: BorderRadius.circular(16),
        onTap: onTap,
        child: Container(
          padding: const EdgeInsets.all(14),
          decoration: BoxDecoration(
              borderRadius: BorderRadius.circular(16),
              border: Border.all(color: Colors.black12)),
          child:
              Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Row(children: [
              Icon(icon, color: color),
              const Spacer(),
              if (onTap != null)
                const Icon(Icons.chevron_right,
                    size: 18, color: Colors.black38),
            ]),
            const SizedBox(height: 8),
            Text(numeric ? money.format(value) : value.toInt().toString(),
                style: const TextStyle(
                    fontSize: 19, fontWeight: FontWeight.bold)),
            Text(label,
                style: const TextStyle(color: Colors.black54, fontSize: 12)),
          ]),
        ),
      ),
    );

/// Lista de pagamentos já recebidos, aberta pelo card "Já recebido".
class PaymentsPage extends StatelessWidget {
  const PaymentsPage({super.key, required this.store});
  final AppStore store;

  @override
  Widget build(BuildContext context) => AnimatedBuilder(
        animation: store,
        builder: (context, _) {
          final entries =
              <({Customer? customer, Debt debt, PaymentRecord payment})>[];
          for (final debt in store.debts) {
            final matches =
                store.customers.where((c) => c.id == debt.customerId);
            final customer = matches.isEmpty ? null : matches.first;
            for (final payment in debt.payments) {
              entries.add((customer: customer, debt: debt, payment: payment));
            }
          }
          entries.sort((a, b) => b.payment.date.compareTo(a.payment.date));
          final recorded =
              entries.fold(0.0, (s, e) => s + e.payment.amount);
          final undated = store.received - recorded;
          return Scaffold(
            appBar: AppBar(title: const Text('Pagamentos recebidos')),
            body: entries.isEmpty && store.received <= 0
                ? const Center(
                    child: Text('Nenhum pagamento recebido ainda.'))
                : ListView(padding: const EdgeInsets.all(16), children: [
                    Text('Total já recebido: ${money.format(store.received)}',
                        style: const TextStyle(
                            fontSize: 20, fontWeight: FontWeight.bold)),
                    if (undated > 0.005) ...[
                      const SizedBox(height: 6),
                      Text('Inclui ${money.format(undated)} de pagamentos '
                          'anteriores sem data registrada.',
                          style: const TextStyle(color: Colors.black54)),
                    ],
                    const SizedBox(height: 12),
                    ...entries.map((e) => Card(
                          color: Colors.white,
                          child: ListTile(
                            leading: const CircleAvatar(
                                backgroundColor: Color(0xFFE6F5EA),
                                child: Icon(Icons.payments_outlined,
                                    color: Color(0xFF138442))),
                            title: Text(e.customer?.name ??
                                store.customerName(e.debt.customerId)),
                            subtitle: Text(
                                '${dates.format(e.payment.date)} • ${e.debt.description}'),
                            trailing: Text(money.format(e.payment.amount),
                                style: const TextStyle(
                                    fontWeight: FontWeight.bold)),
                            onTap: e.customer == null
                                ? null
                                : () => _openCustomerDetail(
                                    context, store, e.customer!),
                          ),
                        )),
                  ]),
          );
        },
      );
}''',
    "card clicável e lista de pagamentos",
)

# --- 5b. Filtro inicial e filtro "Perto de vencer" na aba Clientes.
_rep140(
    """class CustomersPage extends StatefulWidget {
  const CustomersPage({super.key, required this.store});
  final AppStore store;""",
    """class CustomersPage extends StatefulWidget {
  const CustomersPage(
      {super.key, required this.store, this.initialFilter = 'todos'});
  final AppStore store;
  final String initialFilter;""",
    "Clientes com filtro inicial",
)
_rep140(
    """  String _sort = 'nome';
  String _filter = 'todos';""",
    """  String _sort = 'nome';
  late String _filter;

  @override
  void initState() {
    super.initState();
    _filter = widget.initialFilter;
  }""",
    "estado do filtro inicial",
)
_rep140(
    """      if (_filter == 'hoje' && group.status != 'Vence hoje') continue;""",
    """      if (_filter == 'hoje' && group.status != 'Vence hoje') continue;
      if (_filter == 'perto' &&
          group.status != 'Perto de vencer' &&
          group.status != 'Vence hoje') {
        continue;
      }""",
    "filtro perto de vencer",
)
_rep140(
    """              _filterChip('hoje', 'Vence hoje'),
              const SizedBox(width: 8),""",
    """              _filterChip('hoje', 'Vence hoje'),
              const SizedBox(width: 8),
              _filterChip('perto', 'Perto de vencer'),
              const SizedBox(width: 8),""",
    "chip perto de vencer",
)

# --- 2b. Gestão: nome do estabelecimento junto da chave Pix, no mesmo
# card; a seção separada de configurações sai para não duplicar.
_rep140(
    """              Text('Minha chave Pix',
                  style: TextStyle(fontSize: 19, fontWeight: FontWeight.bold)),""",
    """              Text('Estabelecimento e Pix',
                  style: TextStyle(fontSize: 19, fontWeight: FontWeight.bold)),""",
    "título do card estabelecimento/Pix",
)
_rep140(
    """            const Text('Cadastre a sua chave Pix. Ela entra sozinha na '
                'mensagem de cobrança do WhatsApp e no extrato, para o '
                'cliente pagar você.'),""",
    """            const Text('Cadastre o nome do seu estabelecimento e a sua '
                'chave Pix. Eles entram sozinhos na mensagem de cobrança '
                'do WhatsApp, para o cliente saber quem está cobrando e '
                'pagar você.'),""",
    "texto do card estabelecimento/Pix",
)
_rep140(
    """            const SizedBox(height: 12),
            TextField(
              controller: pixKey,""",
    """            const SizedBox(height: 12),
            TextField(
              controller: shopName,
              decoration: InputDecoration(
                labelText: 'Nome do estabelecimento',
                hintText: 'Ex.: Mercadinho do Zé',
                filled: true, fillColor: Colors.white,
                border: OutlineInputBorder(borderRadius: BorderRadius.circular(12)),
              ),
            ),
            const SizedBox(height: 10),
            TextField(
              controller: pixKey,""",
    "campo nome do estabelecimento no card",
)
_rep140(
    """                      content: Text(store.pixKey.isEmpty
                          ? 'Chave Pix apagada. A cobrança vai pedir a chave de novo.'
                          : 'Chave Pix salva. Ela já entra nas próximas cobranças.')));""",
    """                      content: Text(store.pixKey.isEmpty &&
                              store.shopName.isEmpty
                          ? 'Nome e chave Pix apagados.'
                          : 'Nome e chave Pix salvos. Eles já entram nas próximas cobranças.')));""",
    "confirmação nome/Pix",
)
_rep140(
    "              label: const Text('Salvar chave Pix'),",
    "              label: const Text('Salvar nome e chave Pix'),",
    "botão salvar nome/Pix",
)
_rep140(
    """      _sectionTitle('Configurações da loja'),
      const Text('Nome usado nas cobranças pelo WhatsApp, extratos e recibos.'),
      const SizedBox(height: 14),
      TextField(
        controller: shopName,
        decoration: InputDecoration(
          labelText: 'Nome da loja / comerciante',
          filled: true, fillColor: Colors.white,
          border: OutlineInputBorder(borderRadius: BorderRadius.circular(12)),
        ),
      ),
      const SizedBox(height: 10),
      FilledButton.icon(
        onPressed: () async {
          store.shopName = shopName.text.trim();
          store.pixKey = pixKey.text.trim();
          await store.save();
          if (context.mounted) {
            ScaffoldMessenger.of(context).showSnackBar(
              const SnackBar(content: Text('Configurações salvas.')));
          }
        },
        icon: const Icon(Icons.save),
        label: const Text('Salvar configurações'),
      ),
      _sectionTitle('Lembretes de cobrança'),""",
    "      _sectionTitle('Lembretes de cobrança'),",
    "remove configurações duplicadas",
)
# --- 3. Resumo financeiro sai da Gestão (foi para a Início).
_rep140(
    """      _pricingSection(),
      _sectionTitle('Resumo financeiro'),
      _dreRow('Vendas lançadas (fiados)', store.debts.fold(0.0, (s, d) => s + d.amount)),
      _dreRow('Pagamentos recebidos', store.received),
      _dreRow('Contas ainda a receber', store.totalReceivable),
      _dreRow('Valores vencidos', store.overdue),
      const SizedBox(height: 10),
      const Text('Esta é uma visão inicial de contas a receber, não uma DRE contábil completa.',
        style: TextStyle(fontSize: 12, color: Colors.black54)),""",
    "      _pricingSection(),",
    "resumo sai da Gestão",
)
# --- 1b. Compartilhar o app em Gestão, com cópia de reserva se o
# compartilhamento do Android falhar.
_rep140(
    """      OutlinedButton.icon(
        onPressed: () => _manualUpdateCheck(context),
        icon: const Icon(Icons.system_update),
        label: const Text('Verificar atualização'),
      ),
      _pricingSection(),""",
    r"""      OutlinedButton.icon(
        onPressed: () => _manualUpdateCheck(context),
        icon: const Icon(Icons.system_update),
        label: const Text('Verificar atualização'),
      ),
      _sectionTitle('Compartilhar o app'),
      const Text('Envie o Fiado Livre para outro comerciante testar. '
          'Não precisa cadastro nem login: é baixar, instalar e usar.'),
      const SizedBox(height: 10),
      FilledButton.icon(
        onPressed: () async {
          const shareText = 'Oi! Estou usando o app Fiado Livre para '
              'controlar fiado, vendas do dia e preço dos produtos. '
              'Você pode baixar e testar aqui:\n'
              'https://github.com/ssousaadriano-tech/fiado-facil/releases/download/fiado-facil-latest/app-release.apk\n'
              'Depois de baixar, toca no arquivo e em Instalar. Se o '
              'celular avisar que o arquivo pode ser prejudicial, toca '
              'em Manter e permite instalar. Não precisa fazer '
              'cadastro nem login, é só abrir e usar.';
          try {
            await SharePlus.instance.share(
                ShareParams(text: shareText, subject: 'Fiado Livre'));
          } catch (_) {
            await Clipboard.setData(const ClipboardData(text: shareText));
            if (context.mounted) {
              ScaffoldMessenger.of(context).showSnackBar(const SnackBar(
                  content: Text('Não deu para abrir o compartilhamento. '
                      'A mensagem com o link foi copiada: cole no '
                      'WhatsApp de quem você quer enviar.')));
            }
          }
        },
        icon: const Icon(Icons.share),
        label: const Text('Compartilhar o app'),
      ),
      _pricingSection(),""",
    "compartilhar o app em Gestão",
)

# --- 2c. Mensagem de cobrança identifica quem envia, com assinatura.
_rep140(
    "        '${store.shopName.trim().isEmpty ? '' : ' aqui na ${store.shopName.trim()}'}: '",
    "        ': '",
    "tira 'aqui na loja' da cobrança",
)
_rep140(
    """  buffer.writeln('Se já tiver pago, por favor desconsidere. Obrigado!');
  return buffer.toString().trim();
}""",
    """  buffer.writeln('Se já tiver pago, por favor desconsidere. Obrigado!');
  if (store.shopName.trim().isNotEmpty) {
    buffer.writeln('— ${store.shopName.trim()}');
  }
  return buffer.toString().trim();
}""",
    "assinatura na cobrança",
)
# Recibos também assinam com o nome do estabelecimento.
if s.count("  buffer.writeln('Obrigado!');") != 2:
    raise SystemExit("Recibos não localizados (1.4.0).")
s = s.replace(
    "  buffer.writeln('Obrigado!');",
    "  buffer.writeln('Obrigado!');\n"
    "  if (store.shopName.trim().isNotEmpty) {\n"
    "    buffer.writeln('— ${store.shopName.trim()}');\n"
    "  }",
)

# --- 4. Relatório do cliente para enviar: compras e pagamentos em ordem
# de data, totais, saldo que ainda deve, vencimento e Pix.
_report140 = r'''String _statementText(AppStore store, Customer customer) {
  final debts = store.debts.where((d) => d.customerId == customer.id).toList();
  final timeline = <({DateTime date, String line})>[];
  var undatedPayments = 0.0;
  for (final d in debts) {
    final purchaseDate = d.purchaseDate ?? d.due;
    timeline.add((
      date: purchaseDate,
      line: '${dates.format(purchaseDate)} • Compra: ${d.description} — '
          '${money.format(d.amount)} (vence ${dates.format(d.due)})',
    ));
    final recorded = d.payments.fold(0.0, (s, p) => s + p.amount);
    if (d.paid - recorded > 0.005) undatedPayments += d.paid - recorded;
    for (final p in d.payments) {
      timeline.add((
        date: p.date,
        line: '${dates.format(p.date)} • Pagamento: '
            '${money.format(p.amount)} (${d.description})',
      ));
    }
  }
  timeline.sort((a, b) => a.date.compareTo(b.date));
  final totalBought = debts.fold(0.0, (s, d) => s + d.amount);
  final totalPaid = debts.fold(0.0, (s, d) => s + d.paid);
  final balance = _customerBalance(store, customer.id);
  final open = debts.where((d) => d.balance > 0).toList()
    ..sort((a, b) => a.due.compareTo(b.due));
  final buffer = StringBuffer()
    ..writeln('*Relatório de fiado${store.shopName.trim().isEmpty ? '' : ' — ${store.shopName.trim()}'}*')
    ..writeln('Cliente: ${customer.name}')
    ..writeln('Emitido em ${dates.format(DateTime.now())}')
    ..writeln('------------------------------');
  if (timeline.isEmpty) {
    buffer.writeln('Nenhuma compra lançada.');
  }
  for (final entry in timeline) {
    buffer.writeln(entry.line);
  }
  if (undatedPayments > 0.005) {
    buffer.writeln('Pagamentos anteriores (sem data registrada): '
        '${money.format(undatedPayments)}');
  }
  buffer
    ..writeln('------------------------------')
    ..writeln('Total comprado: ${money.format(totalBought)}')
    ..writeln('Total pago: ${money.format(totalPaid)}')
    ..writeln(balance > 0
        ? '*Saldo que ainda deve: ${money.format(balance)}*'
        : '*Conta quitada. Saldo em aberto: ${money.format(0)}*');
  if (open.isNotEmpty) {
    buffer.writeln('Próximo vencimento: ${dates.format(open.first.due)}');
  }
  if (balance > 0 && store.pixKey.trim().isNotEmpty) {
    buffer.writeln('Segue Pix para pagamento: ${store.pixKey.trim()}');
  }
  if (store.shopName.trim().isNotEmpty) {
    buffer.writeln('— ${store.shopName.trim()}');
  }
  return buffer.toString().trim();
}'''
_s140, _n140 = re.subn(
    r"String _statementText\(AppStore store, Customer customer\) \{.*?\n\}\n\nString _receiptText",
    lambda _m: _report140 + "\n\nString _receiptText",
    s,
    count=1,
    flags=re.DOTALL,
)
if _n140 != 1:
    raise SystemExit("Extrato do cliente não localizado (1.4.0).")
s = _s140
_rep140(
    """            OutlinedButton.icon(
              onPressed: () => _shareTextDialog(
                  context, 'Extrato de ${customer.name}', _statementText(store, customer),
                  phone: customer.phone),
              icon: const Icon(Icons.receipt_long),
              label: const Text('Extrato'),
            ),""",
    """            OutlinedButton.icon(
              onPressed: () => _shareTextDialog(
                  context, 'Relatório de ${customer.name}',
                  _statementText(store, customer),
                  phone: customer.phone),
              icon: const Icon(Icons.send_outlined),
              label: const Text('Enviar relatório'),
            ),""",
    "botão Enviar relatório",
)

# --- 2d. Primeira cobrança sem nome/Pix: pede os dois uma vez, editáveis.
_ask140 = r'''/// Na primeira cobrança, se faltar nome do estabelecimento ou chave
/// Pix, pede os dois ali mesmo, editáveis. Retorna os valores para
/// salvar, ou null se a pessoa cancelar a cobrança. "Enviar assim
/// mesmo" mantém o que já estava salvo e não pergunta de novo.
Future<({String shop, String pix})?> _askShopAndPix(
    BuildContext context, AppStore store) async {
  final shopController = TextEditingController(text: store.shopName);
  final pixController = TextEditingController(text: store.pixKey);
  final result = await showDialog<({String shop, String pix})>(
    context: context,
    builder: (ctx) => StatefulBuilder(
      builder: (ctx, set) => AlertDialog(
        title: const Text('Quem está cobrando?'),
        content: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const Text('Coloque o nome do seu estabelecimento e a sua '
                  'chave Pix. Eles entram na mensagem de cobrança, para '
                  'o cliente saber quem está cobrando e pagar você. '
                  'Fica salvo para as próximas cobranças.'),
              const SizedBox(height: 12),
              TextField(
                controller: shopController,
                autofocus: true,
                decoration: InputDecoration(
                  labelText: 'Nome do estabelecimento',
                  hintText: 'Ex.: Mercadinho do Zé',
                  border: OutlineInputBorder(
                      borderRadius: BorderRadius.circular(12)),
                ),
              ),
              const SizedBox(height: 10),
              TextField(
                controller: pixController,
                onChanged: (_) => set(() {}),
                decoration: InputDecoration(
                  labelText: 'Minha chave Pix',
                  hintText: 'CPF, CNPJ, telefone, e-mail ou chave aleatória',
                  border: OutlineInputBorder(
                      borderRadius: BorderRadius.circular(12)),
                ),
              ),
              if (_pixKeyLooksIncomplete(pixController.text))
                const Padding(
                  padding: EdgeInsets.only(top: 8),
                  child: Text(
                      'Confira a chave: ela parece incompleta. '
                      'Você pode salvar mesmo assim.',
                      style: TextStyle(color: Colors.deepOrange)),
                ),
            ],
          ),
        ),
        actions: [
          TextButton(
              onPressed: () => Navigator.pop(ctx),
              child: const Text('Cancelar')),
          TextButton(
              onPressed: () => Navigator.pop(
                  ctx, (shop: store.shopName, pix: store.pixKey)),
              child: const Text('Enviar assim mesmo')),
          FilledButton(
              onPressed: () => Navigator.pop(ctx, (
                    shop: shopController.text.trim(),
                    pix: pixController.text.trim()
                  )),
              child: const Text('Salvar e cobrar')),
        ],
      ),
    ),
  );
  shopController.dispose();
  pixController.dispose();
  return result;
}

'''
_s140, _n140 = re.subn(
    r"/// Pede a chave Pix na hora da cobrança.*?^Future<void> _chargeCustomer",
    lambda _m: _ask140 + "Future<void> _chargeCustomer",
    s,
    count=1,
    flags=re.DOTALL | re.MULTILINE,
)
if _n140 != 1:
    raise SystemExit("Diálogo da chave Pix não localizado (1.4.0).")
s = _s140
_rep140(
    """  if (store.pixKey.trim().isEmpty) {
    final key = await _askPixKey(context, store);
    if (key == null || !context.mounted) return;
    if (key.isNotEmpty) {
      store.pixKey = key;
      await store.save();
      if (!context.mounted) return;
    }
  }""",
    """  if (!store.chargeSetupAsked &&
      (store.shopName.trim().isEmpty || store.pixKey.trim().isEmpty)) {
    final setup = await _askShopAndPix(context, store);
    if (setup == null || !context.mounted) return;
    store.shopName = setup.shop;
    store.pixKey = setup.pix;
    store.chargeSetupAsked = true;
    await store.save();
    if (!context.mounted) return;
  }""",
    "cobrança pede nome e Pix uma vez",
)

# Versão 1.4.0 sincronizada (pubspec + rótulo exibido no app/Sobre).
if "'1.3.1'" not in s:
    raise SystemExit("Rótulo de versão não localizado (1.4.0).")
s = s.replace("'1.3.1'", "'1.4.0'")
_pubspec_140 = Path("pubspec.yaml")
_p140 = _pubspec_140.read_text()
if "version: 1.3.1+16" not in _p140:
    raise SystemExit("Versão do pubspec não localizada (1.4.0).")
_pubspec_140.write_text(_p140.replace("version: 1.3.1+16", "version: 1.4.0+17", 1))

main.write_text(s)
print("Versão 1.4.0: exclusão, estabelecimento/Pix, resumo na Início, "
      "relatório do cliente e cards clicáveis aplicados.")

# ---------------------------------------------------------------------------
# Versão 1.4.1: topo da Início vira dashboard verde com ícones, a pedido
# do Adriano ("Esse resumo financeiro pode ser onde esta essa tela verde?
# Tipo um dashboard com ícones"). O painel verde de Contas a receber ganha
# uma grade clicável com Vencidos, Perto de vencer, Já recebido, Clientes,
# Vendas lançadas (fiados) e Pagamentos recebidos; os cards soltos e o
# card "Resumo financeiro" de baixo saem para não duplicar. Aviso de
# backup, Para cobrar e Acesso rápido continuam.
# ---------------------------------------------------------------------------

def _rep141(old, new, label):
    global s
    if old not in s:
        raise SystemExit(f"Trecho não localizado (1.4.1): {label}")
    s = s.replace(old, new, 1)

# --- Painel verde vira dashboard: total em destaque + grade com ícones.
_rep141(
    """      InkWell(
        borderRadius: BorderRadius.circular(22),
        onTap: () => onOpenCustomers('todos'),
        child: Container(padding: const EdgeInsets.all(20), decoration: BoxDecoration(
        gradient: const LinearGradient(colors: [Color(0xFF087B39), Color(0xFF20B85A)]),
        borderRadius: BorderRadius.circular(22)),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          const Text('CONTAS A RECEBER', style: TextStyle(color: Colors.white70, letterSpacing: 1)),
          const SizedBox(height: 8),
          Text(money.format(store.totalReceivable), style: const TextStyle(color: Colors.white, fontSize: 32, fontWeight: FontWeight.bold)),
          const SizedBox(height: 14),
          Text('${store.debts.length} lançamentos • ${store.customers.length} clientes',
            style: const TextStyle(color: Colors.white)),
        ]))),""",
    """      Container(padding: const EdgeInsets.all(20), decoration: BoxDecoration(
        gradient: const LinearGradient(colors: [Color(0xFF087B39), Color(0xFF20B85A)]),
        borderRadius: BorderRadius.circular(22)),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          InkWell(
            borderRadius: BorderRadius.circular(14),
            onTap: () => onOpenCustomers('todos'),
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              const Row(children: [
                Icon(Icons.account_balance_wallet_outlined,
                    color: Colors.white70, size: 18),
                SizedBox(width: 6),
                Text('CONTAS A RECEBER',
                    style: TextStyle(color: Colors.white70, letterSpacing: 1)),
              ]),
              const SizedBox(height: 8),
              Text(money.format(store.totalReceivable),
                  style: const TextStyle(color: Colors.white, fontSize: 32,
                      fontWeight: FontWeight.bold)),
              const SizedBox(height: 6),
              Text('${store.debts.length} lançamentos • '
                  '${store.customers.length} clientes',
                  style: const TextStyle(color: Colors.white)),
            ]),
          ),
          const SizedBox(height: 16),
          Row(children: [
            Expanded(child: _dashItem('Vencidos', money.format(store.overdue),
                Icons.warning_amber,
                onTap: () => onOpenCustomers('atrasados'))),
            const SizedBox(width: 10),
            Expanded(child: _dashItem('Perto de vencer',
                money.format(store.nearDue), Icons.event,
                onTap: () => onOpenCustomers('perto'))),
          ]),
          const SizedBox(height: 10),
          Row(children: [
            Expanded(child: _dashItem('Já recebido',
                money.format(store.received), Icons.check_circle_outline,
                onTap: () => Navigator.of(context).push(MaterialPageRoute(
                    builder: (_) => PaymentsPage(store: store))))),
            const SizedBox(width: 10),
            Expanded(child: _dashItem('Clientes',
                store.customers.length.toString(), Icons.people_outline,
                onTap: () => onOpenCustomers('todos'))),
          ]),
          const SizedBox(height: 10),
          Row(children: [
            Expanded(child: _dashItem('Vendas lançadas (fiados)',
                money.format(
                    store.debts.fold(0.0, (sum, d) => sum + d.amount)),
                Icons.receipt_long_outlined,
                onTap: () => onOpenCustomers('todos'))),
            const SizedBox(width: 10),
            Expanded(child: _dashItem('Pagamentos recebidos',
                money.format(store.received), Icons.payments_outlined,
                onTap: () => Navigator.of(context).push(MaterialPageRoute(
                    builder: (_) => PaymentsPage(store: store))))),
          ]),
        ])),""",
    "dashboard verde no topo da Início",
)

# --- Cards soltos e Resumo financeiro de baixo saem (subiram para o
# dashboard); Acesso rápido continua logo depois do Para cobrar.
_rep141(
    """      const SizedBox(height: 16),
      Row(children: [
        Expanded(child: _metric('Vencidos', store.overdue, Colors.red,
            Icons.warning_amber,
            onTap: () => onOpenCustomers('atrasados'))),
        const SizedBox(width: 10),
        Expanded(child: _metric('Perto de vencer', store.nearDue,
            Colors.orange, Icons.event,
            onTap: () => onOpenCustomers('perto'))),
      ]),
      const SizedBox(height: 10),
      Row(children: [
        Expanded(child: _metric('Já recebido', store.received, Colors.green,
            Icons.check_circle_outline,
            onTap: () => Navigator.of(context).push(MaterialPageRoute(
                builder: (_) => PaymentsPage(store: store))))),
        const SizedBox(width: 10),
        Expanded(child: _metric('Clientes',
            store.customers.length.toDouble(), Colors.blue,
            Icons.people_outline,
            numeric: false, onTap: () => onOpenCustomers('todos'))),
      ]),
      const SizedBox(height: 22),
      const Text('Resumo financeiro',
          style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold)),
      const SizedBox(height: 10),
      Card(color: Colors.white, child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
        child: Column(children: [
          _dreRow('Vendas lançadas (fiados)',
              store.debts.fold(0.0, (s, d) => s + d.amount)),
          _dreRow('Pagamentos recebidos', store.received),
          _dreRow('Contas ainda a receber', store.totalReceivable),
          _dreRow('Valores vencidos', store.overdue),
        ]),
      )),
      const SizedBox(height: 8),
      const Text(
          'Esta é uma visão inicial de contas a receber, não uma DRE contábil completa.',
          style: TextStyle(fontSize: 12, color: Colors.black54)),
      const SizedBox(height: 22),""",
    "      const SizedBox(height: 22),",
    "remove cards e resumo duplicados",
)

# --- O card de métrica branco vira o item do dashboard verde.
_rep141(
    """Widget _metric(String label, double value, Color color, IconData icon,
        {bool numeric = true, VoidCallback? onTap}) =>
    Material(
      color: Colors.white,
      borderRadius: BorderRadius.circular(16),
      child: InkWell(
        borderRadius: BorderRadius.circular(16),
        onTap: onTap,
        child: Container(
          padding: const EdgeInsets.all(14),
          decoration: BoxDecoration(
              borderRadius: BorderRadius.circular(16),
              border: Border.all(color: Colors.black12)),
          child:
              Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Row(children: [
              Icon(icon, color: color),
              const Spacer(),
              if (onTap != null)
                const Icon(Icons.chevron_right,
                    size: 18, color: Colors.black38),
            ]),
            const SizedBox(height: 8),
            Text(numeric ? money.format(value) : value.toInt().toString(),
                style: const TextStyle(
                    fontSize: 19, fontWeight: FontWeight.bold)),
            Text(label,
                style: const TextStyle(color: Colors.black54, fontSize: 12)),
          ]),
        ),
      ),
    );""",
    """/// Item do dashboard verde da Início: ícone, valor e rótulo sobre o
/// verde, sempre clicável para a lista correspondente.
Widget _dashItem(String label, String value, IconData icon,
        {required VoidCallback onTap}) =>
    Material(
      color: Colors.white.withOpacity(.16),
      borderRadius: BorderRadius.circular(16),
      child: InkWell(
        borderRadius: BorderRadius.circular(16),
        onTap: onTap,
        child: Padding(
          padding: const EdgeInsets.all(12),
          child:
              Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Row(children: [
              Icon(icon, color: Colors.white, size: 20),
              const Spacer(),
              const Icon(Icons.chevron_right,
                  size: 18, color: Colors.white70),
            ]),
            const SizedBox(height: 8),
            Text(value,
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: const TextStyle(color: Colors.white, fontSize: 17,
                    fontWeight: FontWeight.bold)),
            const SizedBox(height: 2),
            Text(label,
                style: const TextStyle(color: Colors.white70, fontSize: 12)),
          ]),
        ),
      ),
    );""",
    "item do dashboard verde",
)

# --- Linha do antigo resumo financeiro não é mais usada.
_rep141(
    """Widget _dreRow(String label, double value) => Padding(
  padding: const EdgeInsets.symmetric(vertical: 7),
  child: Row(mainAxisAlignment: MainAxisAlignment.spaceBetween, children: [
    Text(label), Text(money.format(value), style: const TextStyle(fontWeight: FontWeight.w600))
  ]));


""",
    "",
    "remove linha do resumo antigo",
)

# --- Relatório detalhado do cliente: o que comprou, o que pagou e o que
# está em aberto, em seções separadas (não é a cobrança resumida).
_rep141(
    "String _statementText(AppStore store, Customer customer) {\n  final debts = store.debts.where((d) => d.customerId == customer.id).toList();\n  final timeline = <({DateTime date, String line})>[];\n  var undatedPayments = 0.0;\n  for (final d in debts) {\n    final purchaseDate = d.purchaseDate ?? d.due;\n    timeline.add((\n      date: purchaseDate,\n      line: '${dates.format(purchaseDate)} • Compra: ${d.description} — '\n          '${money.format(d.amount)} (vence ${dates.format(d.due)})',\n    ));\n    final recorded = d.payments.fold(0.0, (s, p) => s + p.amount);\n    if (d.paid - recorded > 0.005) undatedPayments += d.paid - recorded;\n    for (final p in d.payments) {\n      timeline.add((\n        date: p.date,\n        line: '${dates.format(p.date)} • Pagamento: '\n            '${money.format(p.amount)} (${d.description})',\n      ));\n    }\n  }\n  timeline.sort((a, b) => a.date.compareTo(b.date));\n  final totalBought = debts.fold(0.0, (s, d) => s + d.amount);\n  final totalPaid = debts.fold(0.0, (s, d) => s + d.paid);\n  final balance = _customerBalance(store, customer.id);\n  final open = debts.where((d) => d.balance > 0).toList()\n    ..sort((a, b) => a.due.compareTo(b.due));\n  final buffer = StringBuffer()\n    ..writeln('*Relatório de fiado${store.shopName.trim().isEmpty ? '' : ' — ${store.shopName.trim()}'}*')\n    ..writeln('Cliente: ${customer.name}')\n    ..writeln('Emitido em ${dates.format(DateTime.now())}')\n    ..writeln('------------------------------');\n  if (timeline.isEmpty) {\n    buffer.writeln('Nenhuma compra lançada.');\n  }\n  for (final entry in timeline) {\n    buffer.writeln(entry.line);\n  }\n  if (undatedPayments > 0.005) {\n    buffer.writeln('Pagamentos anteriores (sem data registrada): '\n        '${money.format(undatedPayments)}');\n  }\n  buffer\n    ..writeln('------------------------------')\n    ..writeln('Total comprado: ${money.format(totalBought)}')\n    ..writeln('Total pago: ${money.format(totalPaid)}')\n    ..writeln(balance > 0\n        ? '*Saldo que ainda deve: ${money.format(balance)}*'\n        : '*Conta quitada. Saldo em aberto: ${money.format(0)}*');\n  if (open.isNotEmpty) {\n    buffer.writeln('Próximo vencimento: ${dates.format(open.first.due)}');\n  }\n  if (balance > 0 && store.pixKey.trim().isNotEmpty) {\n    buffer.writeln('Segue Pix para pagamento: ${store.pixKey.trim()}');\n  }\n  if (store.shopName.trim().isNotEmpty) {\n    buffer.writeln('— ${store.shopName.trim()}');\n  }\n  return buffer.toString().trim();\n}",
    "String _statementText(AppStore store, Customer customer) {\n  final debts = store.debts.where((d) => d.customerId == customer.id).toList()\n    ..sort((a, b) => (a.purchaseDate ?? a.due).compareTo(b.purchaseDate ?? b.due));\n  final payments = <({DateTime date, double amount, String description})>[];\n  var undatedPayments = 0.0;\n  for (final d in debts) {\n    final recorded = d.payments.fold(0.0, (s, p) => s + p.amount);\n    if (d.paid - recorded > 0.005) undatedPayments += d.paid - recorded;\n    for (final p in d.payments) {\n      payments.add((date: p.date, amount: p.amount, description: d.description));\n    }\n  }\n  payments.sort((a, b) => a.date.compareTo(b.date));\n  final totalBought = debts.fold(0.0, (s, d) => s + d.amount);\n  final totalPaid = debts.fold(0.0, (s, d) => s + d.paid);\n  final balance = _customerBalance(store, customer.id);\n  final open = debts.where((d) => d.balance > 0).toList()\n    ..sort((a, b) => a.due.compareTo(b.due));\n  final buffer = StringBuffer()\n    ..writeln('*Relatório detalhado de fiado'\n        '${store.shopName.trim().isEmpty ? '' : ' — ${store.shopName.trim()}'}*')\n    ..writeln('Cliente: ${customer.name}')\n    ..writeln('Emitido em ${dates.format(DateTime.now())}')\n    ..writeln('------------------------------')\n    ..writeln('*O que comprou*');\n  if (debts.isEmpty) {\n    buffer.writeln('Nenhuma compra lançada.');\n  }\n  for (final d in debts) {\n    buffer.writeln('• ${dates.format(d.purchaseDate ?? d.due)} — '\n        '${d.description}: ${money.format(d.amount)} '\n        '(vence ${dates.format(d.due)})');\n  }\n  buffer\n    ..writeln('Total comprado: ${money.format(totalBought)}')\n    ..writeln('')\n    ..writeln('*O que pagou*');\n  if (payments.isEmpty && undatedPayments <= 0.005) {\n    buffer.writeln('Nenhum pagamento registrado.');\n  }\n  for (final p in payments) {\n    buffer.writeln('• ${dates.format(p.date)} — '\n        '${money.format(p.amount)} (${p.description})');\n  }\n  if (undatedPayments > 0.005) {\n    buffer.writeln('• Pagamentos anteriores (sem data registrada): '\n        '${money.format(undatedPayments)}');\n  }\n  buffer\n    ..writeln('Total pago: ${money.format(totalPaid)}')\n    ..writeln('')\n    ..writeln('*O que está em aberto*');\n  if (open.isEmpty) {\n    buffer.writeln('Conta quitada. Não há saldo em aberto.');\n  } else {\n    for (final d in open) {\n      buffer.writeln('• ${d.description} '\n          '(${dates.format(d.purchaseDate ?? d.due)}): '\n          'comprou ${money.format(d.amount)}, '\n          'pagou ${money.format(d.paid)}, '\n          'falta ${money.format(d.balance)} '\n          '(vence ${dates.format(d.due)})');\n    }\n    buffer.writeln('Próximo vencimento: ${dates.format(open.first.due)}');\n  }\n  buffer\n    ..writeln('------------------------------')\n    ..writeln(balance > 0\n        ? '*Saldo total que ainda deve: ${money.format(balance)}*'\n        : '*Saldo total em aberto: ${money.format(0)}*');\n  if (balance > 0 && store.pixKey.trim().isNotEmpty) {\n    buffer.writeln('Segue Pix para pagamento: ${store.pixKey.trim()}');\n  }\n  if (store.shopName.trim().isNotEmpty) {\n    buffer.writeln('— ${store.shopName.trim()}');\n  }\n  return buffer.toString().trim();\n}",
    "relatório detalhado do cliente",
)

# --- Globo do site na barra superior: passo a passo, privacidade,
# termos e compartilhar o app (site já publicado no GitHub Pages).
_rep141(
    "        appBar: AppBar(title: const Text('Fiado Livre', style: TextStyle(fontWeight: FontWeight.w800)),\n          actions: [IconButton(onPressed: () => _showAbout(context), icon: const Icon(Icons.info_outline))]),",
    "        appBar: AppBar(title: const Text('Fiado Livre', style: TextStyle(fontWeight: FontWeight.w800)),\n          actions: [\n            IconButton(\n              tooltip: 'Site e ajuda',\n              onPressed: () => _showSiteMenu(context),\n              icon: const Icon(Icons.language),\n            ),\n            IconButton(onPressed: () => _showAbout(context), icon: const Icon(Icons.info_outline)),\n          ]),",
    "globo na barra superior",
)
_rep141(
    'void _showAbout(BuildContext context) => showDialog<void>(',
    "const String _siteUrl = 'https://ssousaadriano-tech.github.io/fiado-facil/';\nconst String _privacyUrl =\n    'https://ssousaadriano-tech.github.io/fiado-facil/privacidade.html';\nconst String _termsUrl =\n    'https://ssousaadriano-tech.github.io/fiado-facil/termos.html';\n\n/// Abre uma página do site no navegador; se falhar, mostra a URL para\n/// copiar em vez de erro silencioso.\nFuture<void> _openSiteUrl(BuildContext context, String url) async {\n  var opened = false;\n  try {\n    opened = await launchUrl(Uri.parse(url),\n        mode: LaunchMode.externalApplication);\n  } catch (_) {\n    opened = false;\n  }\n  if (!opened && context.mounted) {\n    await showDialog<void>(\n      context: context,\n      builder: (dialogContext) => AlertDialog(\n        title: const Text('Não deu para abrir o navegador'),\n        content: SelectableText('Copie este endereço e cole no navegador:\\n$url'),\n        actions: [\n          TextButton(\n              onPressed: () => Navigator.pop(dialogContext),\n              child: const Text('Fechar')),\n          FilledButton.icon(\n            onPressed: () async {\n              await Clipboard.setData(ClipboardData(text: url));\n              if (dialogContext.mounted) Navigator.pop(dialogContext);\n              if (context.mounted) {\n                ScaffoldMessenger.of(context).showSnackBar(\n                    const SnackBar(content: Text('Endereço copiado.')));\n              }\n            },\n            icon: const Icon(Icons.copy),\n            label: const Text('Copiar endereço'),\n          ),\n        ],\n      ),\n    );\n  }\n}\n\n/// Menu do globo na barra superior: site com passo a passo, privacidade,\n/// termos e compartilhar o app.\nFuture<void> _showSiteMenu(BuildContext context) async {\n  await showModalBottomSheet<void>(\n    context: context,\n    builder: (sheetContext) => SafeArea(\n      child: Column(mainAxisSize: MainAxisSize.min, children: [\n        const ListTile(\n          leading: Icon(Icons.language, color: Color(0xFF138442)),\n          title: Text('Site e ajuda do Fiado Livre',\n              style: TextStyle(fontWeight: FontWeight.bold)),\n        ),\n        ListTile(\n          leading: const Icon(Icons.menu_book_outlined),\n          title: const Text('Passo a passo de uso'),\n          subtitle: const Text('Aprenda a usar o app, com imagens'),\n          trailing: const Icon(Icons.open_in_new, size: 18),\n          onTap: () {\n            Navigator.pop(sheetContext);\n            _openSiteUrl(context, _siteUrl);\n          },\n        ),\n        ListTile(\n          leading: const Icon(Icons.privacy_tip_outlined),\n          title: const Text('Política de Privacidade'),\n          trailing: const Icon(Icons.open_in_new, size: 18),\n          onTap: () {\n            Navigator.pop(sheetContext);\n            _openSiteUrl(context, _privacyUrl);\n          },\n        ),\n        ListTile(\n          leading: const Icon(Icons.description_outlined),\n          title: const Text('Termos de Uso'),\n          trailing: const Icon(Icons.open_in_new, size: 18),\n          onTap: () {\n            Navigator.pop(sheetContext);\n            _openSiteUrl(context, _termsUrl);\n          },\n        ),\n        ListTile(\n          leading: const Icon(Icons.share_outlined),\n          title: const Text('Compartilhar o app'),\n          subtitle: const Text('Envie para outro comerciante testar'),\n          onTap: () async {\n            Navigator.pop(sheetContext);\n            const shareText = 'Oi! Estou usando o app Fiado Livre para '\n                'controlar fiado, vendas do dia e preço dos produtos. '\n                'Você pode baixar e testar aqui:\\n'\n                'https://github.com/ssousaadriano-tech/fiado-facil/releases/download/fiado-facil-latest/app-release.apk\\n'\n                'Passo a passo de uso: '\n                'https://ssousaadriano-tech.github.io/fiado-facil/\\n'\n                'Depois de baixar, toca no arquivo e em Instalar. Se o '\n                'celular avisar que o arquivo pode ser prejudicial, toca '\n                'em Manter e permite instalar. Não precisa fazer '\n                'cadastro nem login, é só abrir e usar.';\n            try {\n              await SharePlus.instance.share(\n                  ShareParams(text: shareText, subject: 'Fiado Livre'));\n            } catch (_) {\n              await Clipboard.setData(const ClipboardData(text: shareText));\n              if (context.mounted) {\n                ScaffoldMessenger.of(context).showSnackBar(const SnackBar(\n                    content: Text('Não deu para abrir o compartilhamento. '\n                        'A mensagem com o link foi copiada: cole no '\n                        'WhatsApp de quem você quer enviar.')));\n              }\n            }\n          },\n        ),\n        const SizedBox(height: 8),\n      ]),\n    ),\n  );\n}\n\nvoid _showAbout(BuildContext context) => showDialog<void>(",
    "menu do site e ajuda",
)

# Versão 1.4.1 sincronizada (pubspec + rótulo exibido no app/Sobre).
if "'1.4.0'" not in s:
    raise SystemExit("Rótulo de versão não localizado (1.4.1).")
s = s.replace("'1.4.0'", "'1.4.1'")
_pubspec_141 = Path("pubspec.yaml")
_p141 = _pubspec_141.read_text()
if "version: 1.4.0+17" not in _p141:
    raise SystemExit("Versão do pubspec não localizada (1.4.1).")
_pubspec_141.write_text(_p141.replace("version: 1.4.0+17", "version: 1.4.1+18", 1))


# --- 1.4.2: globo do site garantido em todas as abas + botão em Gestão.
# A barra superior é compartilhada pelas 4 abas (Scaffold único da
# HomePage), então o globo já aparece em Início/Vendas/Clientes/Gestão;
# a 1.4.1 foi publicada em etapas com o mesmo número e quem baixou no
# meio ficou sem o globo. Esta versão republica com número novo, deixa o
# globo verde e bem visível e adiciona o botão "Site e ajuda" em Gestão.
def _rep142(old, new, label):
    global s
    if old not in s:
        raise SystemExit(f"Trecho não localizado (1.4.2): {label}")
    s = s.replace(old, new, 1)

_rep142(
    "              icon: const Icon(Icons.language),",
    "              icon: const Icon(Icons.language, color: Color(0xFF138442)),",
    "globo verde e visível na barra compartilhada",
)
_rep142(
    "      _pricingSection(),",
    """      _sectionTitle('Site e ajuda'),
      const Text('Passo a passo de uso com imagens, Política de '
          'Privacidade e Termos de Uso do Fiado Livre.'),
      const SizedBox(height: 10),
      OutlinedButton.icon(
        onPressed: () => _showSiteMenu(context),
        icon: const Icon(Icons.language),
        label: const Text('Site e ajuda'),
      ),
      _pricingSection(),""",
    "botão Site e ajuda em Gestão",
)
if "Icons.language, color: Color(0xFF138442)" not in s or "_showSiteMenu(context)" not in s:
    raise SystemExit("Globo/menu do site não localizado (1.4.2).")

# Versão 1.4.2 sincronizada (pubspec + rótulo exibido no app/Sobre).
if "'1.4.1'" not in s:
    raise SystemExit("Rótulo de versão não localizado (1.4.2).")
s = s.replace("'1.4.1'", "'1.4.2'")
_pubspec_142 = Path("pubspec.yaml")
_p142 = _pubspec_142.read_text()
if "version: 1.4.1+18" not in _p142:
    raise SystemExit("Versão do pubspec não localizada (1.4.2).")
_pubspec_142.write_text(_p142.replace("version: 1.4.1+18", "version: 1.4.2+19", 1))



# --- 1.5.0: polimento visual pedido pelo Adriano.
# - Topo do dashboard em duas linhas separadas: valor em fiado (saldo
#   em aberto dos clientes) e valor das vendas de hoje (aba Vendas),
#   sem misturar venda do dia com fiado.
# - Seção "Para cobrar"/Atrasados sai da Início (já está no dashboard).
# - Cores por status no app inteiro: vencido vermelho, perto de
#   vencer/vence hoje laranja, a vencer/em dia verde, quitado cinza.
def _rep150(old, new, label):
    global s
    if old not in s:
        raise SystemExit(f"Trecho não localizado (1.5.0): {label}")
    s = s.replace(old, new, 1)

def _sub150(pattern, new, label):
    global s
    s2, n = re.subn(pattern, lambda m: new, s, count=1, flags=re.S)
    if n != 1:
        raise SystemExit(f"Trecho não localizado (1.5.0): {label}")
    s = s2

# Tema: botões com altura tocável mínima, cantos consistentes e
# indicador da barra inferior em verde claro.
_rep150(
    """    theme: ThemeData(colorScheme: ColorScheme.fromSeed(seedColor: const Color(0xFF159447)),
      useMaterial3: true, scaffoldBackgroundColor: const Color(0xFFF5F8F5)),""",
    """    theme: ThemeData(
      colorScheme: ColorScheme.fromSeed(seedColor: const Color(0xFF159447)),
      useMaterial3: true,
      scaffoldBackgroundColor: const Color(0xFFF5F8F5),
      cardTheme: CardThemeData(
        elevation: 0,
        shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(16),
            side: const BorderSide(color: Color(0xFFE1E8E1))),
      ),
      filledButtonTheme: FilledButtonThemeData(
        style: FilledButton.styleFrom(
          minimumSize: const Size(0, 48),
          shape: RoundedRectangleBorder(
              borderRadius: BorderRadius.circular(12)),
        ),
      ),
      outlinedButtonTheme: OutlinedButtonThemeData(
        style: OutlinedButton.styleFrom(
          minimumSize: const Size(0, 48),
          shape: RoundedRectangleBorder(
              borderRadius: BorderRadius.circular(12)),
        ),
      ),
      navigationBarTheme: const NavigationBarThemeData(
        indicatorColor: Color(0xFFCDEED6),
      ),
    ),""",
    "tema com botões tocáveis e cantos consistentes",
)

# Cores por status, num lugar só, usadas no dashboard, em Clientes e
# no detalhe do cliente.
_rep150(
    "class DashboardPage extends StatelessWidget {",
    """/// Cores por status do fiado, iguais no app inteiro:
/// vencido vermelho, perto de vencer/vence hoje laranja,
/// a vencer/em dia verde e quitado/sem saldo cinza.
const Color _statusRed = Color(0xFFC62828);
const Color _statusOrange = Color(0xFFEF6C00);
const Color _statusGreen = Color(0xFF138442);
const Color _statusGrey = Color(0xFF757575);

Color _statusColor(String status) => switch (status) {
      'Vencido' || 'Atrasado' => _statusRed,
      'Perto de vencer' || 'Vence hoje' => _statusOrange,
      'Quitado' || 'Sem fiados' => _statusGrey,
      _ => _statusGreen,
    };

/// Marcador quadrado na cor do status (vermelho para vencido etc.).
Widget _statusSquare(Color color) => Container(
      width: 10,
      height: 10,
      decoration: BoxDecoration(
          color: color, borderRadius: BorderRadius.circular(2)),
    );

class DashboardPage extends StatelessWidget {""",
    "cores e marcador quadrado por status",
)

# A seção "Para cobrar" sai da Início: remove o método das listas de
# alerta e o bloco que a montava. A cobrança continua pelo dashboard
# (Vencidos/Perto de vencer abrem Clientes filtrado, com Cobrar).
_sub150(
    r"  Widget _alertSection\(.*?\n  @override\n  Widget build",
    "  @override\n  Widget build",
    "remoção das listas de alerta da Início",
)
_sub150(
    r"      if \(store\.remindersEnabled\) \.\.\.\[.*?\n      \],\n      const SizedBox\(height: 22\),",
    "      const SizedBox(height: 22),",
    "remoção da seção Para cobrar da Início",
)

# Cálculos do dashboard: fiado em aberto separado das vendas do dia.
_sub150(
    r"    final today = _dateOnly\(DateTime\.now\(\)\);\n    final open =.*?    final needsBackup =",
    """    final today = _dateOnly(DateTime.now());
    final open = store.debts.where((d) => d.balance > 0).toList();
    final openCustomers = open.map((d) => d.customerId).toSet().length;
    final aVencer = store.debts
        .where((d) => d.status == 'Em dia')
        .fold(0.0, (sum, d) => sum + d.balance);
    final salesToday = store.sales
        .where((v) => _dateOnly(v.date) == today)
        .fold(0.0, (sum, v) => sum + v.amount);
    final salesMonth = store.sales
        .where((v) => v.date.year == today.year && v.date.month == today.month)
        .fold(0.0, (sum, v) => sum + v.amount);
    final needsBackup =""",
    "cálculos separados de fiado e vendas",
)

# Topo do dashboard em duas linhas: valor em fiado e valor das vendas.
_sub150(
    r"          InkWell\(\n            borderRadius: BorderRadius\.circular\(14\),\n            onTap: \(\) => onOpenCustomers\('todos'\),.*?          const SizedBox\(height: 16\),",
    """          InkWell(
            borderRadius: BorderRadius.circular(14),
            onTap: () => onOpenCustomers('todos'),
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              const Row(children: [
                Icon(Icons.receipt_long_outlined,
                    color: Colors.white70, size: 18),
                SizedBox(width: 6),
                Expanded(
                  child: Text('VALOR EM FIADO',
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: TextStyle(color: Colors.white70, letterSpacing: 1)),
                ),
                Icon(Icons.chevron_right, color: Colors.white70, size: 18),
              ]),
              const SizedBox(height: 6),
              Text(money.format(store.totalReceivable),
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(color: Colors.white, fontSize: 30,
                      fontWeight: FontWeight.bold)),
              const SizedBox(height: 4),
              Text(open.isEmpty
                  ? 'Nenhum fiado em aberto'
                  : '${open.length} lançamento(s) em aberto • '
                      '$openCustomers cliente(s) devendo',
                  style: const TextStyle(color: Colors.white)),
            ]),
          ),
          const Padding(
            padding: EdgeInsets.symmetric(vertical: 14),
            child: Divider(height: 1, color: Colors.white24),
          ),
          InkWell(
            borderRadius: BorderRadius.circular(14),
            onTap: () => onNavigate(1),
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              const Row(children: [
                Icon(Icons.point_of_sale_outlined,
                    color: Colors.white70, size: 18),
                SizedBox(width: 6),
                Expanded(
                  child: Text('VALOR DAS VENDAS DE HOJE',
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: TextStyle(color: Colors.white70, letterSpacing: 1)),
                ),
                Icon(Icons.chevron_right, color: Colors.white70, size: 18),
              ]),
              const SizedBox(height: 6),
              Text(money.format(salesToday),
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(color: Colors.white, fontSize: 30,
                      fontWeight: FontWeight.bold)),
              const SizedBox(height: 4),
              Text('Vendas do mês: ${money.format(salesMonth)}',
                  style: const TextStyle(color: Colors.white)),
            ]),
          ),
          const SizedBox(height: 16),""",
    "duas linhas no topo do dashboard",
)

# Grade do dashboard com cor por status e sem números duplicados:
# saem "Vendas lançadas (fiados)" e "Pagamentos recebidos" (repetiam
# o fiado bruto e o já recebido); entram "A vencer" e "Vendas do mês".
_sub150(
    r"          Row\(children: \[\n            Expanded\(child: _dashItem\('Vencidos'.*?        \]\)\),\n      if \(needsBackup\)",
    """          Row(children: [
            Expanded(child: _dashItem('Vencidos', money.format(store.overdue),
                Icons.warning_amber,
                accent: _statusRed,
                onTap: () => onOpenCustomers('atrasados'))),
            const SizedBox(width: 10),
            Expanded(child: _dashItem('Perto de vencer',
                money.format(store.nearDue), Icons.event,
                accent: _statusOrange,
                onTap: () => onOpenCustomers('perto'))),
          ]),
          const SizedBox(height: 10),
          Row(children: [
            Expanded(child: _dashItem('A vencer', money.format(aVencer),
                Icons.event_available_outlined,
                accent: const Color(0xFF2E7D32),
                onTap: () => onOpenCustomers('emdia'))),
            const SizedBox(width: 10),
            Expanded(child: _dashItem('Já recebido',
                money.format(store.received), Icons.check_circle_outline,
                accent: const Color(0xFF00897B),
                onTap: () => Navigator.of(context).push(MaterialPageRoute(
                    builder: (_) => PaymentsPage(store: store))))),
          ]),
          const SizedBox(height: 10),
          Row(children: [
            Expanded(child: _dashItem('Clientes',
                store.customers.length.toString(), Icons.people_outline,
                accent: const Color(0xFF1565C0),
                onTap: () => onOpenCustomers('todos'))),
            const SizedBox(width: 10),
            Expanded(child: _dashItem('Vendas do mês',
                money.format(salesMonth), Icons.point_of_sale_outlined,
                accent: const Color(0xFF6A1B9A),
                onTap: () => onNavigate(1))),
          ]),
        ])),
      if (needsBackup)""",
    "grade do dashboard com cores e sem duplicar números",
)

# Item do dashboard com selo colorido na cor do status.
_rep150(
    """Widget _dashItem(String label, String value, IconData icon,
        {required VoidCallback onTap}) =>""",
    """Widget _dashItem(String label, String value, IconData icon,
        {required VoidCallback onTap, Color accent = Colors.white}) =>""",
    "item do dashboard com cor de status",
)
_rep150(
    """            Row(children: [
              Icon(icon, color: Colors.white, size: 20),
              const Spacer(),""",
    """            Row(children: [
              Container(
                width: 30,
                height: 30,
                decoration: BoxDecoration(
                    color: accent,
                    borderRadius: BorderRadius.circular(8)),
                child: Icon(icon, color: Colors.white, size: 18),
              ),
              const Spacer(),""",
    "selo colorido do item do dashboard",
)

# Gestão: o interruptor do "Para cobrar" perde o sentido; vira uma
# explicação curta de onde cobrar agora.
_sub150(
    r"      _sectionTitle\('Lembretes de cobrança'\),\n      SwitchListTile\(.*?\n      \),\n      _sectionTitle\('Backup dos dados'\),",
    """      _sectionTitle('Cobrança'),
      const Text('Quem está vencido ou perto de vencer aparece no '
          'dashboard da Início, em vermelho e laranja. Toque em '
          'Vencidos ou Perto de vencer para abrir a lista e cobrar '
          'no WhatsApp com a mensagem pronta.'),
      _sectionTitle('Backup dos dados'),""",
    "Gestão sem interruptor do Para cobrar",
)

# Clientes: filtro novo "A vencer", chips coloridos por status,
# marcador quadrado e saldo na cor do status.
_rep150(
    """  Widget _filterChip(String value, String label) => ChoiceChip(
        label: Text(label),
        selected: _filter == value,
        onSelected: (_) => setState(() => _filter = value),
      );""",
    """  Widget _filterChip(String value, String label, [Color? color]) =>
      ChoiceChip(
        avatar: color == null ? null : _statusSquare(color),
        label: Text(label),
        selected: _filter == value,
        selectedColor: color?.withOpacity(.18),
        side: color == null ? null : BorderSide(color: color.withOpacity(.55)),
        onSelected: (_) => setState(() => _filter = value),
      );""",
    "chips de filtro coloridos",
)
_rep150(
    """      if (_filter == 'quitados' && group.balance > 0) continue;""",
    """      if (_filter == 'emdia' && group.status != 'Em dia') continue;
      if (_filter == 'quitados' && group.balance > 0) continue;""",
    "filtro A vencer em Clientes",
)
_rep150(
    """              _filterChip('todos', 'Todos'),
              const SizedBox(width: 8),
              _filterChip('atrasados', 'Atrasados'),
              const SizedBox(width: 8),
              _filterChip('hoje', 'Vence hoje'),
              const SizedBox(width: 8),
              _filterChip('perto', 'Perto de vencer'),
              const SizedBox(width: 8),
              _filterChip('quitados', 'Quitados'),""",
    """              _filterChip('todos', 'Todos'),
              const SizedBox(width: 8),
              _filterChip('atrasados', 'Atrasados', _statusRed),
              const SizedBox(width: 8),
              _filterChip('hoje', 'Vence hoje', _statusOrange),
              const SizedBox(width: 8),
              _filterChip('perto', 'Perto de vencer', _statusOrange),
              const SizedBox(width: 8),
              _filterChip('emdia', 'A vencer', _statusGreen),
              const SizedBox(width: 8),
              _filterChip('quitados', 'Quitados', _statusGrey),""",
    "chips com cor por status e A vencer",
)
_rep150(
    """                    final color = status == 'Vencido'
                        ? Colors.red
                        : (status == 'Vence hoje' ||
                                status == 'Perto de vencer')
                            ? Colors.orange
                            : status == 'Quitado'
                                ? Colors.grey
                                : Colors.green;""",
    """                    final color = _statusColor(status);""",
    "cor do status no card de Clientes",
)
_rep150(
    """                                        Icon(Icons.circle,
                                            size: 9, color: color),""",
    """                                        _statusSquare(color),""",
    "quadrado de status no card de Clientes",
)
_rep150(
    """                                              color: settled
                                                  ? Colors.black38
                                                  : const Color(0xFF138442))),""",
    """                                              color: settled
                                                  ? _statusGrey
                                                  : color)),""",
    "saldo na cor do status",
)

# Ações do card com cores próprias: Cobrar verde, Fiado azul,
# Pagar verde-azulado, Editar neutro, Excluir vermelho.
_rep150(
    """                            _cardAction(
                                Icons.add_card,
                                'Fiado',
                                () => _addDebt(context, store,
                                    initialCustomerId: c.id)),""",
    """                            _cardAction(
                                Icons.add_card,
                                'Fiado',
                                () => _addDebt(context, store,
                                    initialCustomerId: c.id),
                                color: const Color(0xFF1565C0)),""",
    "ação Fiado azul",
)
_rep150(
    """                            _cardAction(
                                Icons.payments_outlined,
                                'Pagar',
                                balance > 0
                                    ? () => _registerCustomerPayment(
                                        context, store, c)
                                    : null),""",
    """                            _cardAction(
                                Icons.payments_outlined,
                                'Pagar',
                                balance > 0
                                    ? () => _registerCustomerPayment(
                                        context, store, c)
                                    : null,
                                color: const Color(0xFF00897B)),""",
    "ação Pagar verde-azulada",
)
_rep150(
    """                            _cardAction(Icons.edit_outlined, 'Editar',
                                () => _editCustomer(context, store, c)),""",
    """                            _cardAction(Icons.edit_outlined, 'Editar',
                                () => _editCustomer(context, store, c),
                                color: const Color(0xFF616161)),""",
    "ação Editar neutra",
)
_rep150(
    "                                color: Colors.red),",
    "                                color: _statusRed),",
    "ação Excluir vermelha",
)

# Detalhe do cliente: saldo na cor do status mais urgente, compra com
# quadrado e status coloridos e botões com cores próprias.
_rep150(
    """      final balance = _customerBalance(store, customer.id);
      return Scaffold(""",
    """      final balance = _customerBalance(store, customer.id);
      final detailStatus = debts.any((d) => d.status == 'Vencido')
          ? 'Vencido'
          : debts.any((d) => d.status == 'Perto de vencer')
              ? 'Perto de vencer'
              : balance > 0
                  ? 'Em dia'
                  : 'Quitado';
      return Scaffold(""",
    "status mais urgente no detalhe",
)
_rep150(
    """          Text('Saldo em aberto: ${money.format(balance)}',
              style: const TextStyle(fontSize: 22, fontWeight: FontWeight.bold)),""",
    """          Row(children: [
            _statusSquare(_statusColor(detailStatus)),
            const SizedBox(width: 8),
            Expanded(
              child: Text('Saldo em aberto: ${money.format(balance)}',
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: TextStyle(
                      fontSize: 22,
                      fontWeight: FontWeight.bold,
                      color: _statusColor(detailStatus))),
            ),
          ]),""",
    "saldo do detalhe na cor do status",
)
_rep150(
    """            FilledButton.icon(
              onPressed: balance > 0 ? () => _chargeCustomer(context, store, customer) : null,
              icon: const Icon(Icons.chat),
              label: const Text('Cobrar no WhatsApp'),
            ),""",
    """            FilledButton.icon(
              style: FilledButton.styleFrom(
                  backgroundColor: _statusGreen,
                  foregroundColor: Colors.white),
              onPressed: balance > 0 ? () => _chargeCustomer(context, store, customer) : null,
              icon: const Icon(Icons.chat),
              label: const Text('Cobrar no WhatsApp'),
            ),""",
    "botão Cobrar verde no detalhe",
)
_rep150(
    """            FilledButton.icon(
              onPressed: balance > 0
                  ? () => _registerCustomerPayment(context, store, customer)
                  : null,
              icon: const Icon(Icons.payments_outlined),
              label: const Text('Registrar pagamento'),
            ),""",
    """            FilledButton.icon(
              style: FilledButton.styleFrom(
                  backgroundColor: const Color(0xFF00897B),
                  foregroundColor: Colors.white),
              onPressed: balance > 0
                  ? () => _registerCustomerPayment(context, store, customer)
                  : null,
              icon: const Icon(Icons.payments_outlined),
              label: const Text('Registrar pagamento'),
            ),""",
    "botão Pagar verde-azulado no detalhe",
)
_rep150(
    """            OutlinedButton.icon(
              onPressed: () => _editCustomer(context, store, customer),
              icon: const Icon(Icons.edit_outlined),
              label: const Text('Editar cliente'),
            ),""",
    """            OutlinedButton.icon(
              style: OutlinedButton.styleFrom(
                  foregroundColor: const Color(0xFF616161)),
              onPressed: () => _editCustomer(context, store, customer),
              icon: const Icon(Icons.edit_outlined),
              label: const Text('Editar cliente'),
            ),""",
    "botão Editar neutro no detalhe",
)
_rep150(
    """              icon: const Icon(Icons.delete_outline, color: Colors.red),
              label: const Text('Excluir cliente', style: TextStyle(color: Colors.red)),""",
    """              style: OutlinedButton.styleFrom(
                  foregroundColor: _statusRed,
                  side: const BorderSide(color: _statusRed)),
              icon: const Icon(Icons.delete_outline, color: _statusRed),
              label: const Text('Excluir cliente', style: TextStyle(color: _statusRed)),""",
    "botão Excluir vermelho no detalhe",
)
_rep150(
    """                Text('${d.purchaseDate == null ? '' : 'Compra em ${dates.format(d.purchaseDate!)} • '}'
                    'Vence ${dates.format(d.due)} • ${d.status}'
                    '${d.balance > 0 ? ' • Saldo ${money.format(d.balance)}' : ''}',
                    style: const TextStyle(color: Colors.black54, fontSize: 13)),""",
    """                const SizedBox(height: 4),
                Row(children: [
                  _statusSquare(_statusColor(d.status)),
                  const SizedBox(width: 6),
                  Expanded(
                    child: Text(
                        '${d.status == 'Vencido' ? 'Atrasado' : d.status}'
                        ' • Vence ${dates.format(d.due)}'
                        '${d.balance > 0 ? ' • Saldo ${money.format(d.balance)}' : ''}',
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: TextStyle(
                            color: _statusColor(d.status),
                            fontSize: 13,
                            fontWeight: FontWeight.w600)),
                  ),
                ]),
                if (d.purchaseDate != null)
                  Text('Compra em ${dates.format(d.purchaseDate!)}',
                      style: const TextStyle(
                          color: Colors.black54, fontSize: 13)),""",
    "compra com quadrado e status coloridos no detalhe",
)

# Vendas: cada lançamento com selo verde, para leitura rápida.
_rep150(
    """                            child: Row(children: [
                              const Expanded(
                                child: Text('Venda',""",
    """                            child: Row(children: [
                              Container(
                                width: 30,
                                height: 30,
                                decoration: BoxDecoration(
                                    color: const Color(0xFFE6F5EA),
                                    borderRadius: BorderRadius.circular(8)),
                                child: const Icon(
                                    Icons.point_of_sale_outlined,
                                    color: _statusGreen,
                                    size: 18),
                              ),
                              const SizedBox(width: 10),
                              const Expanded(
                                child: Text('Venda',""",
    "selo verde nos lançamentos de venda",
)

# Conferências finais do polimento.
for _needle in ("VALOR EM FIADO", "VALOR DAS VENDAS DE HOJE", "A vencer",
                "_statusSquare", "_statusColor"):
    if _needle not in s:
        raise SystemExit(f"Polimento não localizado (1.5.0): {_needle}")
if "Para cobrar" in s or "Vendas lançadas (fiados)" in s:
    raise SystemExit("Texto antigo ainda presente (1.5.0).")

# Versão 1.5.0 sincronizada (pubspec + rótulo exibido no app/Sobre).
if "'1.4.2'" not in s:
    raise SystemExit("Rótulo de versão não localizado (1.5.0).")
s = s.replace("'1.4.2'", "'1.5.0'")
_pubspec_150 = Path("pubspec.yaml")
_p150 = _pubspec_150.read_text()
if "version: 1.4.2+19" not in _p150:
    raise SystemExit("Versão do pubspec não localizada (1.5.0).")
_pubspec_150.write_text(_p150.replace("version: 1.4.2+19", "version: 1.5.0+20", 1))

# --- 1.5.1: relatório do cliente limpo, uma informação por linha.
# Pedido do Adriano: apenas o que a pessoa comprou, o valor e o total,
# sem repetir a compra nas seções comprou/pagou/em aberto.
_report151 = r'''String _statementText(AppStore store, Customer customer) {
  final open = store.debts
      .where((d) => d.customerId == customer.id && d.balance > 0)
      .toList()
    ..sort((a, b) =>
        (a.purchaseDate ?? a.due).compareTo(b.purchaseDate ?? b.due));
  final balance = _customerBalance(store, customer.id);
  final buffer = StringBuffer();
  if (store.shopName.trim().isNotEmpty) {
    buffer.writeln('*${store.shopName.trim()}*');
  }
  buffer.writeln('Cliente: ${customer.name}');
  if (open.isEmpty || balance <= 0) {
    buffer
      ..writeln('')
      ..writeln('Conta quitada. Não há saldo em aberto.');
    return buffer.toString().trim();
  }
  for (final d in open) {
    buffer.writeln('');
    if (d.purchaseDate != null) {
      buffer.writeln('Compra em ${dates.format(d.purchaseDate!)}');
    }
    final items = d.description
        .split(', ')
        .map((item) => item.trim())
        .where((item) => item.isNotEmpty)
        .toList();
    if (items.isEmpty) {
      buffer.writeln('• Compra');
    } else {
      for (final item in items) {
        buffer.writeln('• $item');
      }
    }
    buffer.writeln('Valor: ${money.format(d.balance)}');
  }
  buffer
    ..writeln('')
    ..writeln('*Total: ${money.format(balance)}*');
  if (store.pixKey.trim().isNotEmpty) {
    buffer.writeln('Pix para pagamento: ${store.pixKey.trim()}');
  }
  return buffer.toString().trim();
}'''
s, _n151 = re.subn(
    r"String _statementText\(AppStore store, Customer customer\) \{.*?\n\}\n\nString _receiptText",
    lambda _m: _report151 + "\n\nString _receiptText",
    s,
    count=1,
    flags=re.S,
)
if _n151 != 1:
    raise SystemExit("Função do relatório não localizada (1.5.1).")
for _old151 in ("*O que comprou*", "*O que pagou*", "*O que está em aberto*",
                "Relatório detalhado de fiado"):
    if _old151 in s:
        raise SystemExit(f"Texto antigo do relatório ainda presente (1.5.1): {_old151}")

# Versão 1.5.1 sincronizada (pubspec + rótulo exibido no app/Sobre).
if "'1.5.0'" not in s:
    raise SystemExit("Rótulo de versão não localizado (1.5.1).")
s = s.replace("'1.5.0'", "'1.5.1'")
_pubspec_151 = Path("pubspec.yaml")
_p151 = _pubspec_151.read_text()
if "version: 1.5.0+20" not in _p151:
    raise SystemExit("Versão do pubspec não localizada (1.5.1).")
_pubspec_151.write_text(_p151.replace("version: 1.5.0+20", "version: 1.5.1+21", 1))

main.write_text(s)
print("Versão 1.5.1: relatório do cliente limpo, uma informação por linha.")

# --- 1.6.0: pacote aprovado pelo Adriano em 2026-12-26.
# 1) Relatório de cobrança agrupado por dia (data uma vez só).
# 2) Mensagem da venda do dia ao registrar um fiado novo.
# 3) Relatório completo (comprou/pagou/falta) ao registrar pagamento.
# 4) Quantidade comprada + valor de cada um no fiado, total calculado.
# Campos novos (quantity/unitPrice) são opcionais no JSON: registros
# antigos sem eles carregam e se comportam como antes.
s = main.read_text()

def _rep160(old, new, label):
    global s
    if old not in s:
        raise SystemExit(f"Trecho não localizado (1.6.0): {label}")
    s = s.replace(old, new, 1)

def _sub160(pattern, new, label):
    global s
    s, _n = re.subn(pattern, lambda _m: new, s, count=1, flags=re.S)
    if _n != 1:
        raise SystemExit(f"Trecho não localizado (1.6.0): {label}")

# Modelo: quantidade e valor unitário opcionais, com fallback no JSON.
_rep160(
    """class Debt {
  Debt({required this.id, required this.customerId, required this.description,
    required this.amount, required this.due, this.paid = 0, this.purchaseDate});
  final String id;
  final String customerId;
  String description;
  double amount;
  DateTime due;
  double paid;
  DateTime? purchaseDate;""",
    """class Debt {
  Debt({required this.id, required this.customerId, required this.description,
    required this.amount, required this.due, this.paid = 0, this.purchaseDate,
    this.quantity, this.unitPrice});
  final String id;
  final String customerId;
  String description;
  double amount;
  DateTime due;
  double paid;
  DateTime? purchaseDate;
  double? quantity;
  double? unitPrice;""",
    "modelo Debt",
)
_rep160(
    """  Map<String, dynamic> toJson() => {'id': id, 'customerId': customerId,
    'description': description, 'amount': amount, 'due': due.toIso8601String(), 'paid': paid,
    'purchaseDate': purchaseDate?.toIso8601String(),
    'payments': payments.map((p) => p.toJson()).toList()};
  factory Debt.fromJson(Map<String, dynamic> j) => Debt(
    id: j['id'], customerId: j['customerId'], description: j['description'],
    amount: (j['amount'] as num).toDouble(), due: DateTime.parse(j['due']),
    paid: (j['paid'] as num?)?.toDouble() ?? 0,
    purchaseDate: j['purchaseDate'] == null ? null : DateTime.tryParse(j['purchaseDate'].toString()))""",
    """  Map<String, dynamic> toJson() => {'id': id, 'customerId': customerId,
    'description': description, 'amount': amount, 'due': due.toIso8601String(), 'paid': paid,
    'purchaseDate': purchaseDate?.toIso8601String(),
    'quantity': quantity, 'unitPrice': unitPrice,
    'payments': payments.map((p) => p.toJson()).toList()};
  factory Debt.fromJson(Map<String, dynamic> j) => Debt(
    id: j['id'], customerId: j['customerId'], description: j['description'],
    amount: (j['amount'] as num).toDouble(), due: DateTime.parse(j['due']),
    paid: (j['paid'] as num?)?.toDouble() ?? 0,
    purchaseDate: j['purchaseDate'] == null ? null : DateTime.tryParse(j['purchaseDate'].toString()),
    quantity: (j['quantity'] as num?)?.toDouble(),
    unitPrice: (j['unitPrice'] as num?)?.toDouble())""",
    "JSON do Debt",
)

# Store: addDebt devolve o registro criado (para a mensagem da venda do
# dia) e aceita quantidade/valor unitário; updateDebt também.
_rep160(
    """  void addDebt(String customerId, String description, double amount, DateTime due,
      {DateTime? purchaseDate}) {
    debts.add(Debt(id: DateTime.now().microsecondsSinceEpoch.toString(),
      customerId: customerId, description: description, amount: amount, due: due,
      purchaseDate: purchaseDate ?? DateTime.now()));
    save();
  }""",
    """  Debt addDebt(String customerId, String description, double amount, DateTime due,
      {DateTime? purchaseDate, double? quantity, double? unitPrice}) {
    final debt = Debt(id: DateTime.now().microsecondsSinceEpoch.toString(),
      customerId: customerId, description: description, amount: amount, due: due,
      purchaseDate: purchaseDate ?? DateTime.now(),
      quantity: quantity, unitPrice: unitPrice);
    debts.add(debt);
    save();
    return debt;
  }""",
    "addDebt",
)
_rep160(
    """  void updateDebt(Debt debt, {required String description, required double amount,
      required DateTime due, DateTime? purchaseDate}) {
    debt.description = description;
    debt.amount = amount < debt.paid ? debt.paid : amount;
    debt.due = due;
    debt.purchaseDate = purchaseDate;
    save();
  }""",
    """  void updateDebt(Debt debt, {required String description, required double amount,
      required DateTime due, DateTime? purchaseDate,
      double? quantity, double? unitPrice}) {
    debt.description = description;
    debt.amount = amount < debt.paid ? debt.paid : amount;
    debt.due = due;
    debt.purchaseDate = purchaseDate;
    debt.quantity = quantity;
    debt.unitPrice = unitPrice;
    save();
  }""",
    "updateDebt",
)

# Textos: relatório agrupado por dia, venda do dia e relatório completo.
_texts160 = r'''String _fmtQuantity(double q) {
  if (q == q.roundToDouble()) return q.toInt().toString();
  return q
      .toStringAsFixed(2)
      .replaceAll(RegExp(r'0+$'), '')
      .replaceAll(RegExp(r'\.$'), '')
      .replaceAll('.', ',');
}

/// Linhas de uma compra: com quantidade, "• 2 x sabão — R$ 28,00";
/// descrição antiga com itens separados por vírgula+espaço quebra em
/// linhas, sem partir valores como "14,00".
List<String> _debtItemLines(Debt d, double value) {
  if (d.quantity != null && d.unitPrice != null) {
    final desc = d.description.trim().isEmpty ? 'Compra' : d.description.trim();
    return ['• ${_fmtQuantity(d.quantity!)} x $desc — ${money.format(value)}'];
  }
  final items = d.description
      .split(', ')
      .map((item) => item.trim())
      .where((item) => item.isNotEmpty)
      .toList();
  if (items.isEmpty) return ['• Compra — ${money.format(value)}'];
  if (items.length == 1) return ['• ${items.first} — ${money.format(value)}'];
  return [...items.map((item) => '• $item'), 'Valor: ${money.format(value)}'];
}

/// Compras agrupadas por dia: a data aparece uma vez só por dia.
void _writeGroupedPurchases(
    StringBuffer buffer, List<Debt> debts, double Function(Debt) valueOf) {
  String? lastDay;
  for (final d in debts) {
    final day = dates.format(d.purchaseDate ?? d.due);
    if (day != lastDay) {
      buffer.writeln('');
      buffer.writeln(day);
      lastDay = day;
    }
    for (final line in _debtItemLines(d, valueOf(d))) {
      buffer.writeln(line);
    }
  }
}

void _writeTextHeader(StringBuffer buffer, AppStore store, Customer customer) {
  if (store.shopName.trim().isNotEmpty) {
    buffer.writeln('*${store.shopName.trim()}*');
  }
  buffer.writeln('Cliente: ${customer.name}');
}

/// Relatório de cobrança: só compras em aberto, agrupadas por dia.
String _statementText(AppStore store, Customer customer) {
  final open = store.debts
      .where((d) => d.customerId == customer.id && d.balance > 0)
      .toList()
    ..sort((a, b) =>
        (a.purchaseDate ?? a.due).compareTo(b.purchaseDate ?? b.due));
  final balance = _customerBalance(store, customer.id);
  final buffer = StringBuffer();
  _writeTextHeader(buffer, store, customer);
  if (open.isEmpty || balance <= 0) {
    buffer
      ..writeln('')
      ..writeln('Conta quitada. Não há saldo em aberto.');
    return buffer.toString().trim();
  }
  _writeGroupedPurchases(buffer, open, (d) => d.balance);
  buffer
    ..writeln('')
    ..writeln('*Total: ${money.format(balance)}*');
  if (store.pixKey.trim().isNotEmpty) {
    buffer.writeln('Pix para pagamento: ${store.pixKey.trim()}');
  }
  return buffer.toString().trim();
}

/// Mensagem da venda do dia: só a compra que acabou de ser lançada.
String _saleText(AppStore store, Customer customer, Debt debt) {
  final purchaseDate = debt.purchaseDate ?? DateTime.now();
  final today = DateTime.now();
  final isToday = purchaseDate.year == today.year &&
      purchaseDate.month == today.month &&
      purchaseDate.day == today.day;
  final buffer = StringBuffer();
  _writeTextHeader(buffer, store, customer);
  buffer
    ..writeln('')
    ..writeln(isToday
        ? 'Compra de hoje (${dates.format(purchaseDate)})'
        : 'Compra em ${dates.format(purchaseDate)}');
  for (final line in _debtItemLines(debt, debt.amount)) {
    buffer.writeln(line);
  }
  buffer
    ..writeln('')
    ..writeln('Valor da compra: ${money.format(debt.amount)}')
    ..writeln(
        'Total em aberto: ${money.format(_customerBalance(store, customer.id))}');
  return buffer.toString().trim();
}

/// Relatório completo para enviar ao registrar um pagamento: o que
/// comprou (agrupado por dia), o que pagou e quanto ainda falta.
String _fullStatementText(AppStore store, Customer customer,
    {double? justPaid, DateTime? paidDate}) {
  final debts = store.debts.where((d) => d.customerId == customer.id).toList()
    ..sort((a, b) =>
        (a.purchaseDate ?? a.due).compareTo(b.purchaseDate ?? b.due));
  final payments = <({DateTime date, double amount})>[];
  var undatedPayments = 0.0;
  for (final d in debts) {
    final recorded = d.payments.fold(0.0, (s, p) => s + p.amount);
    if (d.paid - recorded > 0.005) undatedPayments += d.paid - recorded;
    for (final p in d.payments) {
      payments.add((date: p.date, amount: p.amount));
    }
  }
  payments.sort((a, b) => a.date.compareTo(b.date));
  final totalBought = debts.fold(0.0, (s, d) => s + d.amount);
  final totalPaid = debts.fold(0.0, (s, d) => s + d.paid);
  final balance = _customerBalance(store, customer.id);
  final buffer = StringBuffer();
  _writeTextHeader(buffer, store, customer);
  if (justPaid != null && justPaid > 0) {
    buffer
      ..writeln('')
      ..writeln('Pagamento registrado: ${money.format(justPaid)}'
          '${paidDate == null ? '' : ' em ${dates.format(paidDate)}'}');
  }
  buffer
    ..writeln('')
    ..writeln('*O que comprou*');
  if (debts.isEmpty) {
    buffer
      ..writeln('')
      ..writeln('Nenhuma compra lançada.');
  } else {
    _writeGroupedPurchases(buffer, debts, (d) => d.amount);
  }
  buffer
    ..writeln('')
    ..writeln('Total comprado: ${money.format(totalBought)}')
    ..writeln('')
    ..writeln('*O que pagou*');
  if (payments.isEmpty && undatedPayments <= 0.005) {
    buffer.writeln('Nenhum pagamento registrado.');
  }
  for (final p in payments) {
    buffer.writeln('• ${dates.format(p.date)} — ${money.format(p.amount)}');
  }
  if (undatedPayments > 0.005) {
    buffer.writeln(
        '• Pagamentos anteriores: ${money.format(undatedPayments)}');
  }
  buffer
    ..writeln('Total pago: ${money.format(totalPaid)}')
    ..writeln('')
    ..writeln(balance > 0
        ? '*Ainda falta: ${money.format(balance)}*'
        : '*Conta quitada. Não há saldo em aberto.*');
  if (balance > 0 && store.pixKey.trim().isNotEmpty) {
    buffer.writeln('Pix para pagamento: ${store.pixKey.trim()}');
  }
  return buffer.toString().trim();
}'''
_sub160(
    r"String _statementText\(AppStore store, Customer customer\) \{.*?\n\}\n\nString _receiptText",
    _texts160 + "\n\nString _receiptText",
    "textos do relatório/venda/completo",
)

# Ao pagar, oferece o relatório completo (WhatsApp/Copiar/Fechar).
_rep160(
    """  await _showReceiptDialog(context, customer,
      _receiptText(store, customer, debt, applied, date: payment.date));""",
    """  await _shareTextDialog(context, 'Pagamento registrado',
      _fullStatementText(store, customer,
          justPaid: applied, paidDate: payment.date),
      phone: customer.phone);""",
    "relatório completo no pagamento da compra",
)
_rep160(
    """  await _showReceiptDialog(context, customer,
      _customerReceiptText(store, customer, totalApplied, payment.date, parts));""",
    """  await _shareTextDialog(context, 'Pagamento registrado',
      _fullStatementText(store, customer,
          justPaid: totalApplied, paidDate: payment.date),
      phone: customer.phone);""",
    "relatório completo no pagamento do cliente",
)

# Novo fiado: quantidade + valor de cada um, total calculado, e ao
# salvar oferece enviar a mensagem da venda do dia ao cliente.
_add_debt_160 = r'''Future<void> _addDebt(BuildContext context, AppStore store, {String? initialCustomerId}) async {
  if (store.customers.isEmpty) {
    ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Cadastre um cliente primeiro ou escolha um contato.')));
  }
  final description = TextEditingController(text: 'Compra');
  final quantity = TextEditingController(text: '1');
  final unitPrice = TextEditingController();
  String? customer = store.customers.any((c) => c.id == initialCustomerId)
      ? initialCustomerId
      : (store.customers.isEmpty ? null : store.customers.first.id);
  final today = DateTime.now();
  DateTime purchaseDate = DateTime(today.year, today.month, today.day);
  DateTime due = DateTime.now().add(const Duration(days: 7));

  Future<void> chooseDebtContact(BuildContext dialogContext, StateSetter setDialog) async {
    try {
      // Ver chooseContact: sem pedir READ_CONTACTS em runtime, o plugin
      // consulta a agenda sem permissão e o Android mata o app.
      final granted = await FlutterContacts.requestPermission(readonly: true);
      if (!dialogContext.mounted) return;
      if (!granted) {
        ScaffoldMessenger.of(context).showSnackBar(const SnackBar(
          content: Text('Permissão de contatos negada. Para buscar na agenda, permita o acesso aos contatos ou cadastre o cliente manualmente.')));
        return;
      }
      final Contact? selected = await FlutterContacts.openExternalPick();
      if (!dialogContext.mounted || selected == null) return;
      var contact = selected;
      if (contact.phones.isEmpty) {
        final full = await FlutterContacts.getContact(contact.id, withProperties: true);
        if (!dialogContext.mounted) return;
        if (full != null) contact = full;
      }
      if (contact.phones.isEmpty) {
        ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Esse contato não tem telefone cadastrado.')));
        return;
      }
      String normalize(String value) => value.replaceAll(RegExp(r'[^0-9]'), '');
      final phone = contact.phones.first.number;
      final normalizedPhone = normalize(phone);
      var existing = store.customers.where((c) =>
        normalizedPhone.isNotEmpty && normalize(c.phone) == normalizedPhone).toList();
      if (existing.isNotEmpty) {
        setDialog(() => customer = existing.first.id);
      } else {
        store.addCustomer(contact.displayName, phone);
        if (store.customers.isNotEmpty) setDialog(() => customer = store.customers.last.id);
      }
    } catch (error) {
      if (context.mounted) ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Não foi possível abrir os contatos: $error')));
    }
  }

  double? totalOf() {
    final qty = _parseMoneyInput(quantity.text);
    final unit = _parseMoneyInput(unitPrice.text);
    if (qty == null || unit == null || qty <= 0 || unit <= 0) return null;
    return (qty * unit * 100).round() / 100;
  }

  String? formError;
  final ok = await showDialog<bool>(context: context, builder: (ctx) => StatefulBuilder(builder: (ctx, set) {
    final total = totalOf();
    return AlertDialog(
    insetPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 24),
    title: const Text('Novo fiado'),
    content: SingleChildScrollView(child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.start, children: [
      const Text('Cliente', style: TextStyle(fontWeight: FontWeight.w600)),
      const SizedBox(height: 6),
      DropdownButtonFormField<String>(
        value: customer,
        isExpanded: true,
        hint: const Text('Escolha um cliente'),
        decoration: const InputDecoration(
          border: OutlineInputBorder(),
          helperText: 'Toque para escolher quem comprou fiado'),
        items: store.customers.map((c) => DropdownMenuItem(value: c.id, child: Text(c.name, overflow: TextOverflow.ellipsis))).toList(),
        onChanged: (v) { if (v != null) set(() { customer = v; formError = null; }); }),
      Align(alignment: Alignment.centerLeft, child: TextButton.icon(
        onPressed: () => chooseDebtContact(ctx, set),
        icon: const Icon(Icons.contacts_outlined),
        label: const Text('Buscar nos contatos do celular'),
      )),
      TextField(controller: description, decoration: const InputDecoration(labelText: 'Produto / descrição', hintText: 'Ex.: sabão')),
      Row(children: [
        Expanded(child: TextField(controller: quantity,
          keyboardType: const TextInputType.numberWithOptions(decimal: true),
          onChanged: (_) => set(() => formError = null),
          decoration: const InputDecoration(labelText: 'Quantidade', hintText: 'Ex.: 2'))),
        const SizedBox(width: 12),
        Expanded(child: TextField(controller: unitPrice,
          keyboardType: const TextInputType.numberWithOptions(decimal: true),
          textInputAction: TextInputAction.done,
          onChanged: (_) => set(() => formError = null),
          decoration: const InputDecoration(labelText: 'Valor de cada um (R\$)', hintText: 'Ex.: 14,00', prefixText: 'R\$ '))),
      ]),
      const SizedBox(height: 8),
      Text(total == null
          ? 'Total da compra: informe a quantidade e o valor de cada um.'
          : 'Total da compra: ${money.format(total)}',
        style: const TextStyle(fontSize: 16, fontWeight: FontWeight.bold)),
      if (formError != null) Padding(
        padding: const EdgeInsets.only(top: 10),
        child: Text(formError!, style: const TextStyle(color: Colors.red, fontWeight: FontWeight.w600))),
      const SizedBox(height: 10),
      Row(children: [const Text('Data da compra: '), TextButton(onPressed: () async {
        final d = await showDatePicker(context: ctx, initialDate: purchaseDate,
          firstDate: DateTime.now().subtract(const Duration(days: 3650)),
          lastDate: DateTime.now());
        if (d != null) set(() => purchaseDate = d);
      }, child: Text(dates.format(purchaseDate)))]),
      Row(children: [const Text('Vencimento: '), TextButton(onPressed: () async {
        final d = await showDatePicker(context: ctx, initialDate: due,
          firstDate: DateTime.now().subtract(const Duration(days: 365)),
          lastDate: DateTime.now().add(const Duration(days: 3650)));
        if (d != null) set(() => due = d);
      }, child: Text(dates.format(due)))])
    ])),
    actions: [TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancelar')),
      FilledButton(onPressed: () {
        final qty = _parseMoneyInput(quantity.text);
        final unit = _parseMoneyInput(unitPrice.text);
        if (customer == null) {
          set(() => formError = 'Escolha um cliente ou busque nos contatos do celular.');
          return;
        }
        if (qty == null || qty <= 0) {
          set(() => formError = 'Informe a quantidade comprada, por exemplo 2.');
          return;
        }
        if (unit == null || unit <= 0) {
          set(() => formError = 'Informe o valor de cada um, por exemplo 14,00.');
          return;
        }
        Navigator.pop(ctx, true);
      }, child: const Text('Salvar fiado'))]);
  }));
  final qty = _parseMoneyInput(quantity.text);
  final unit = _parseMoneyInput(unitPrice.text);
  final value = totalOf();
  if (ok == true && customer != null && value != null && value > 0) {
    final desc = description.text.trim().isEmpty ? 'Compra' : description.text.trim();
    final debt = store.addDebt(customer!, desc, value, due,
        purchaseDate: purchaseDate, quantity: qty, unitPrice: unit);
    if (context.mounted) {
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(
        content: Text('Fiado de ${money.format(value)} para ${store.customerName(customer!)} salvo.')));
      final matches = store.customers.where((c) => c.id == customer);
      if (matches.isNotEmpty) {
        await _shareTextDialog(context, 'Venda do dia',
            _saleText(store, matches.first, debt),
            phone: matches.first.phone);
      }
    }
  }
  description.dispose();
  quantity.dispose();
  unitPrice.dispose();
}'''
_sub160(
    r"Future<void> _addDebt\(BuildContext context, AppStore store, \{String\? initialCustomerId\}\) async \{.*?\n\}\n\nFuture<double\?> _amountDialog",
    _add_debt_160 + "\n\nFuture<double?> _amountDialog",
    "novo fiado com quantidade",
)

# Editar fiado: quantidade e valor de cada um opcionais; registros
# antigos sem quantidade continuam editando só pelo total.
_edit_debt_160 = r'''Future<void> _editDebt(BuildContext context, AppStore store, Debt debt) async {
  final description = TextEditingController(text: debt.description);
  final quantity = TextEditingController(
      text: debt.quantity == null ? '' : _fmtQuantity(debt.quantity!));
  final unitPrice = TextEditingController(
      text: debt.unitPrice == null
          ? ''
          : debt.unitPrice!.toStringAsFixed(2).replaceAll('.', ','));
  final amount = TextEditingController(
      text: debt.amount.toStringAsFixed(2).replaceAll('.', ','));
  DateTime? purchaseDate = debt.purchaseDate;
  DateTime due = debt.due;
  String? error;

  DateTime clampDate(DateTime d, DateTime first, DateTime last) =>
      d.isBefore(first) ? first : (d.isAfter(last) ? last : d);

  void syncTotal() {
    final qty = _parseMoneyInput(quantity.text);
    final unit = _parseMoneyInput(unitPrice.text);
    if (qty != null && unit != null && qty > 0 && unit > 0) {
      amount.text =
          ((qty * unit * 100).round() / 100).toStringAsFixed(2).replaceAll('.', ',');
    }
  }

  final ok = await showDialog<bool>(context: context, builder: (ctx) =>
      StatefulBuilder(builder: (ctx, set) => AlertDialog(
        title: const Text('Editar fiado'),
        content: SingleChildScrollView(child: Column(mainAxisSize: MainAxisSize.min, children: [
          TextField(controller: description,
              decoration: const InputDecoration(labelText: 'Produto / descrição')),
          Row(children: [
            Expanded(child: TextField(controller: quantity,
              keyboardType: const TextInputType.numberWithOptions(decimal: true),
              onChanged: (_) => set(() { error = null; syncTotal(); }),
              decoration: const InputDecoration(labelText: 'Quantidade', hintText: 'Ex.: 2'))),
            const SizedBox(width: 12),
            Expanded(child: TextField(controller: unitPrice,
              keyboardType: const TextInputType.numberWithOptions(decimal: true),
              onChanged: (_) => set(() { error = null; syncTotal(); }),
              decoration: const InputDecoration(labelText: 'Valor de cada um (R\$)', hintText: 'Ex.: 14,00', prefixText: 'R\$ '))),
          ]),
          const SizedBox(height: 6),
          const Align(alignment: Alignment.centerLeft, child: Text(
            'Quantidade e valor de cada um calculam o total. '
            'Deixe os dois em branco para informar só o total.',
            style: TextStyle(color: Colors.black54, fontSize: 12))),
          TextField(controller: amount,
              keyboardType: const TextInputType.numberWithOptions(decimal: true),
              onChanged: (_) => set(() => error = null),
              decoration: const InputDecoration(labelText: 'Valor total (R\$)')),
          if (debt.paid > 0) ...[
            const SizedBox(height: 6),
            Align(alignment: Alignment.centerLeft, child: Text(
              'Já pago neste fiado: ${money.format(debt.paid)}. '
              'O total não pode ficar menor que isso.',
              style: const TextStyle(color: Colors.black54, fontSize: 12))),
          ],
          const SizedBox(height: 10),
          Row(children: [const Text('Data da compra: '), TextButton(onPressed: () async {
            final first = DateTime.now().subtract(const Duration(days: 3650));
            final last = DateTime.now();
            final d = await showDatePicker(context: ctx,
                initialDate: clampDate(purchaseDate ?? last, first, last),
                firstDate: first, lastDate: last);
            if (d != null) set(() => purchaseDate = d);
          }, child: Text(purchaseDate == null ? 'Não informada' : dates.format(purchaseDate!)))]),
          Row(children: [const Text('Vencimento: '), TextButton(onPressed: () async {
            final first = DateTime.now().subtract(const Duration(days: 3650));
            final last = DateTime.now().add(const Duration(days: 3650));
            final d = await showDatePicker(context: ctx,
                initialDate: clampDate(due, first, last),
                firstDate: first, lastDate: last);
            if (d != null) set(() => due = d);
          }, child: Text(dates.format(due)))]),
          if (error != null) ...[
            const SizedBox(height: 8),
            Align(alignment: Alignment.centerLeft, child: Text(error!,
                style: const TextStyle(color: Colors.red, fontSize: 13))),
          ],
        ])),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false),
              child: const Text('Cancelar')),
          FilledButton(onPressed: () {
            final qtyText = quantity.text.trim();
            final unitText = unitPrice.text.trim();
            final qty = _parseMoneyInput(quantity.text);
            final unit = _parseMoneyInput(unitPrice.text);
            final value = _parseMoneyInput(amount.text);
            if ((qtyText.isEmpty) != (unitText.isEmpty)) {
              set(() => error = 'Preencha a quantidade e o valor de cada um, '
                  'ou deixe os dois em branco e informe só o total.');
            } else if (qtyText.isNotEmpty && (qty == null || qty <= 0)) {
              set(() => error = 'Informe uma quantidade maior que zero, por exemplo 2.');
            } else if (unitText.isNotEmpty && (unit == null || unit <= 0)) {
              set(() => error = 'Informe o valor de cada um maior que zero, por exemplo 14,00.');
            } else if (value == null || value <= 0) {
              set(() => error = 'Informe um valor total maior que zero.');
            } else if (value < debt.paid - 0.005) {
              set(() => error = 'Já foram pagos ${money.format(debt.paid)} neste fiado, '
                  'então o total não pode ser menor que isso.');
            } else {
              Navigator.pop(ctx, true);
            }
          }, child: const Text('Salvar alterações')),
        ],
      )));
  final value = _parseMoneyInput(amount.text);
  if (ok == true && value != null && value > 0) {
    final desc = description.text.trim();
    final hasQuantity =
        quantity.text.trim().isNotEmpty && unitPrice.text.trim().isNotEmpty;
    store.updateDebt(debt,
        description: desc.isEmpty ? 'Compra' : desc,
        amount: value, due: due, purchaseDate: purchaseDate,
        quantity: hasQuantity ? _parseMoneyInput(quantity.text) : null,
        unitPrice: hasQuantity ? _parseMoneyInput(unitPrice.text) : null);
    if (context.mounted) {
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(
          content: Text('Fiado atualizado. Total: ${money.format(debt.amount)}.')));
    }
  }
  description.dispose();
  quantity.dispose();
  unitPrice.dispose();
  amount.dispose();
}'''
_sub160(
    r"Future<void> _editDebt\(BuildContext context, AppStore store, Debt debt\) async \{.*?\n\}\n\nFuture<void> _editCustomer",
    _edit_debt_160 + "\n\nFuture<void> _editCustomer",
    "editar fiado com quantidade",
)

# Conferências finais e versão 1.6.0 sincronizada.
for _needle160 in ("Compra de hoje", "Total em aberto", "O que comprou",
                   "Ainda falta", "Quantidade", "Valor de cada um",
                   "Total da compra", "'quantity': quantity"):
    if _needle160 not in s:
        raise SystemExit(f"Melhoria não localizada (1.6.0): {_needle160}")
if "'1.5.1'" not in s:
    raise SystemExit("Rótulo de versão não localizado (1.6.0).")
s = s.replace("'1.5.1'", "'1.6.0'")
_pubspec_160 = Path("pubspec.yaml")
_p160 = _pubspec_160.read_text()
if "version: 1.5.1+21" not in _p160:
    raise SystemExit("Versão do pubspec não localizada (1.6.0).")
_pubspec_160.write_text(_p160.replace("version: 1.5.1+21", "version: 1.6.0+22", 1))

main.write_text(s)
print("Versão 1.6.0: relatório por dia, venda do dia, relatório completo "
      "ao pagar e quantidade no fiado.")


# --- 1.6.1: correção do cálculo da quantidade (relato do Adriano:
# 2 kiboa a R$ 10,00 ficava R$ 10,00 em vez de R$ 20,00). A conta
# quantidade x valor já existia, mas o campo Quantidade vinha
# preenchido com "1" e passava despercebido. Agora a quantidade
# começa vazia e é obrigatória, tocar nos campos seleciona o
# conteúdo para substituir, o total mostra a conta feita
# ("2 x R$ 10,00 = R$ 20,00") e a edição recalcula o valor salvo
# a partir de quantidade x valor de cada um.
s = main.read_text()

def _rep161(old, new, label):
    global s
    if old not in s:
        raise SystemExit(f"Trecho não localizado (1.6.1): {label}")
    s = s.replace(old, new, 1)

# Novo fiado: quantidade começa vazia (obrigatória), não mais "1".
_rep161(
    "  final quantity = TextEditingController(text: '1');",
    "  final quantity = TextEditingController();",
    "quantidade vazia no novo fiado",
)

# Novo fiado: tocar em quantidade/valor seleciona o conteúdo.
_rep161(
    """        Expanded(child: TextField(controller: quantity,
          keyboardType: const TextInputType.numberWithOptions(decimal: true),""",
    """        Expanded(child: TextField(controller: quantity,
          onTap: () => quantity.selection = TextSelection(
              baseOffset: 0, extentOffset: quantity.text.length),
          keyboardType: const TextInputType.numberWithOptions(decimal: true),""",
    "selecionar quantidade no novo fiado",
)
_rep161(
    """        Expanded(child: TextField(controller: unitPrice,
          keyboardType: const TextInputType.numberWithOptions(decimal: true),""",
    """        Expanded(child: TextField(controller: unitPrice,
          onTap: () => unitPrice.selection = TextSelection(
              baseOffset: 0, extentOffset: unitPrice.text.length),
          keyboardType: const TextInputType.numberWithOptions(decimal: true),""",
    "selecionar valor no novo fiado",
)

# Novo fiado: total mostra a conta, para conferir antes de salvar.
_rep161(
    """      Text(total == null
          ? 'Total da compra: informe a quantidade e o valor de cada um.'
          : 'Total da compra: ${money.format(total)}',""",
    """      Text(total == null
          ? 'Total da compra: informe a quantidade e o valor de cada um.'
          : 'Total da compra: '
              '${_fmtQuantity(_parseMoneyInput(quantity.text)!)} x '
              '${money.format(_parseMoneyInput(unitPrice.text)!)} = '
              '${money.format(total)}',""",
    "total com a conta no novo fiado",
)

# Editar fiado: tocar em quantidade/valor seleciona o conteúdo.
_rep161(
    """            Expanded(child: TextField(controller: quantity,
              keyboardType: const TextInputType.numberWithOptions(decimal: true),""",
    """            Expanded(child: TextField(controller: quantity,
              onTap: () => quantity.selection = TextSelection(
                  baseOffset: 0, extentOffset: quantity.text.length),
              keyboardType: const TextInputType.numberWithOptions(decimal: true),""",
    "selecionar quantidade na edição",
)
_rep161(
    """            Expanded(child: TextField(controller: unitPrice,
              keyboardType: const TextInputType.numberWithOptions(decimal: true),""",
    """            Expanded(child: TextField(controller: unitPrice,
              onTap: () => unitPrice.selection = TextSelection(
                  baseOffset: 0, extentOffset: unitPrice.text.length),
              keyboardType: const TextInputType.numberWithOptions(decimal: true),""",
    "selecionar valor na edição",
)

# Editar fiado: com quantidade e valor preenchidos, o valor salvo é
# sempre quantidade x valor de cada um, mesmo se o campo de total
# tiver sido mexido depois.
_rep161(
    """  final value = _parseMoneyInput(amount.text);
  if (ok == true && value != null && value > 0) {
    final desc = description.text.trim();
    final hasQuantity =
        quantity.text.trim().isNotEmpty && unitPrice.text.trim().isNotEmpty;""",
    """  final hasQuantity =
      quantity.text.trim().isNotEmpty && unitPrice.text.trim().isNotEmpty;
  final qtyValue = _parseMoneyInput(quantity.text);
  final unitValue = _parseMoneyInput(unitPrice.text);
  final value = hasQuantity && qtyValue != null && unitValue != null
      ? (qtyValue * unitValue * 100).round() / 100
      : _parseMoneyInput(amount.text);
  if (ok == true && value != null && value > 0) {
    final desc = description.text.trim();""",
    "total recalculado ao salvar a edição",
)

# Conferências finais e versão 1.6.1 sincronizada.
for _needle161 in ("final quantity = TextEditingController();",
                   "Total da compra: '",
                   "qtyValue * unitValue"):
    if _needle161 not in s:
        raise SystemExit(f"Correção não localizada (1.6.1): {_needle161}")
if "TextEditingController(text: '1')" in s:
    raise SystemExit("Quantidade ainda pré-preenchida (1.6.1).")
if "'1.6.0'" not in s:
    raise SystemExit("Rótulo de versão não localizado (1.6.1).")
s = s.replace("'1.6.0'", "'1.6.1'")
_pubspec_161 = Path("pubspec.yaml")
_p161 = _pubspec_161.read_text()
if "version: 1.6.0+22" not in _p161:
    raise SystemExit("Versão do pubspec não localizada (1.6.1).")
_pubspec_161.write_text(_p161.replace("version: 1.6.0+22", "version: 1.6.1+23", 1))

main.write_text(s)
print("Versão 1.6.1: quantidade obrigatória e total multiplicando "
      "(2 x R$ 10,00 = R$ 20,00).")


# --- 1.6.2: mensagem da compra do dia óbvia e completa.
# Relato do Adriano: "Nao estou achando mensagem da compra do dia e o
# saldo para envio do cliente a cada compra". Diagnóstico: a mensagem
# já aparecia ao salvar em todos os caminhos (todos chamam _addDebt),
# mas só naquele instante, num diálogo genérico "Venda do dia", sem
# vencimento, sem Pix, sem saudação e sem nenhum botão para reenviar
# depois de fechar. Agora: diálogo dedicado "Compra registrada" com
# botão grande "Enviar no WhatsApp" (ou Copiar/Compartilhar quando não
# há telefone válido), mensagem completa com vencimento, saldo total
# em aberto depois da compra e Pix, e botão permanente "Mensagem da
# última compra" no detalhe do cliente para reenviar quando quiser.
s = main.read_text()

def _rep162(old, new, label):
    global s
    if old not in s:
        raise SystemExit(f"Trecho não localizado (1.6.2): {label}")
    s = s.replace(old, new, 1)

def _sub162(pattern, new, label):
    global s
    s, _n = re.subn(pattern, lambda _m: new, s, count=1, flags=re.S)
    if _n != 1:
        raise SystemExit(f"Trecho não localizado (1.6.2): {label}")

# Mensagem da compra completa: saudação, data, item com a conta
# (quantidade x valor = total), vencimento, saldo total em aberto
# depois desta compra, Pix e nome do estabelecimento. Uma informação
# por linha, sem duplicar o relatório completo.
_sale162 = r'''/// Mensagem da compra do dia: só a compra que acabou de ser lançada,
/// com vencimento e o saldo total em aberto depois dela.
String _saleText(AppStore store, Customer customer, Debt debt) {
  final purchaseDate = debt.purchaseDate ?? DateTime.now();
  final today = DateTime.now();
  final isToday = purchaseDate.year == today.year &&
      purchaseDate.month == today.month &&
      purchaseDate.day == today.day;
  final firstName = customer.name.trim().split(' ').first;
  final buffer = StringBuffer();
  if (store.shopName.trim().isNotEmpty) {
    buffer.writeln('*${store.shopName.trim()}*');
  }
  buffer
    ..writeln('Olá, $firstName!')
    ..writeln('')
    ..writeln(isToday
        ? 'Compra de hoje (${dates.format(purchaseDate)})'
        : 'Compra em ${dates.format(purchaseDate)}');
  if (debt.quantity != null && debt.unitPrice != null) {
    final desc =
        debt.description.trim().isEmpty ? 'Compra' : debt.description.trim();
    buffer.writeln('• ${_fmtQuantity(debt.quantity!)} x $desc'
        ' (${_fmtQuantity(debt.quantity!)} x '
        '${money.format(debt.unitPrice!)} = ${money.format(debt.amount)})');
  } else {
    for (final line in _debtItemLines(debt, debt.amount)) {
      buffer.writeln(line);
    }
  }
  buffer
    ..writeln('')
    ..writeln('Valor da compra: ${money.format(debt.amount)}')
    ..writeln('Vencimento: ${dates.format(debt.due)}')
    ..writeln('*Saldo total em aberto: '
        '${money.format(_customerBalance(store, customer.id))}*');
  if (store.pixKey.trim().isNotEmpty) {
    buffer.writeln('Pix para pagamento: ${store.pixKey.trim()}');
  }
  if (store.shopName.trim().isNotEmpty) {
    buffer.writeln('— ${store.shopName.trim()}');
  }
  return buffer.toString().trim();
}'''
_sub162(
    r"/// Mensagem da venda do dia: só a compra que acabou de ser lançada\.\nString _saleText\(AppStore store, Customer customer, Debt debt\) \{.*?\n\}\n\n/// Relatório completo",
    _sale162 + "\n\n/// Relatório completo",
    "mensagem da compra completa",
)

# Diálogo dedicado da compra registrada: impossível não ver o botão
# de enviar. Sem telefone válido, Copiar/Compartilhar viram o caminho.
_sale_dialog162 = r'''
/// Diálogo da compra registrada: mostra a mensagem da compra do dia
/// com botão grande de enviar ao cliente. Sem WhatsApp válido, oferece
/// copiar/compartilhar em vez de travar.
Future<void> _showSaleMessageDialog(
    BuildContext context, AppStore store, Customer customer, Debt debt) async {
  final text = _saleText(store, customer, debt);
  final validPhone =
      _normalizePhone(customer.phone) != null ? customer.phone : null;
  await showDialog<void>(
    context: context,
    builder: (dialogContext) => AlertDialog(
      title: const Text('Compra registrada'),
      content: SingleChildScrollView(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            const Text(
              'Envie a mensagem da compra para o cliente:',
              style: TextStyle(fontWeight: FontWeight.w600),
            ),
            const SizedBox(height: 10),
            Container(
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(
                color: const Color(0xFFE6F5EA),
                borderRadius: BorderRadius.circular(12),
              ),
              child: SelectableText(text),
            ),
            if (validPhone == null) ...[
              const SizedBox(height: 10),
              const Text(
                'Este cliente não tem WhatsApp válido cadastrado. '
                'Copie ou compartilhe a mensagem.',
                style: TextStyle(color: Colors.black54, fontSize: 13),
              ),
            ],
            const SizedBox(height: 14),
            if (validPhone != null)
              FilledButton.icon(
                style: FilledButton.styleFrom(
                  backgroundColor: const Color(0xFF138442),
                  foregroundColor: Colors.white,
                  minimumSize: const Size.fromHeight(52),
                ),
                onPressed: () {
                  Navigator.pop(dialogContext);
                  _openWhatsApp(context, validPhone, text);
                },
                icon: const Icon(Icons.chat),
                label: const Text('Enviar no WhatsApp',
                    style: TextStyle(fontSize: 16)),
              ),
            const SizedBox(height: 8),
            Row(children: [
              Expanded(
                child: OutlinedButton.icon(
                  onPressed: () async {
                    await Clipboard.setData(ClipboardData(text: text));
                    if (dialogContext.mounted) {
                      Navigator.pop(dialogContext);
                    }
                    if (context.mounted) {
                      ScaffoldMessenger.of(context).showSnackBar(
                          const SnackBar(
                              content: Text('Mensagem copiada.')));
                    }
                  },
                  icon: const Icon(Icons.copy),
                  label: const Text('Copiar'),
                ),
              ),
              const SizedBox(width: 8),
              Expanded(
                child: OutlinedButton.icon(
                  onPressed: () async {
                    Navigator.pop(dialogContext);
                    await SharePlus.instance.share(ShareParams(text: text));
                  },
                  icon: const Icon(Icons.share),
                  label: const Text('Compartilhar'),
                ),
              ),
            ]),
          ],
        ),
      ),
      actions: [
        TextButton(
          onPressed: () => Navigator.pop(dialogContext),
          child: const Text('Agora não'),
        ),
      ],
    ),
  );
}
'''
_rep162(
    "Future<void> _chargeCustomer(BuildContext context, AppStore store, Customer customer, {Debt? debt}) async {",
    _sale_dialog162 +
    "\nFuture<void> _chargeCustomer(BuildContext context, AppStore store, Customer customer, {Debt? debt}) async {",
    "diálogo dedicado da compra",
)

# Ao salvar o fiado (todos os caminhos passam por _addDebt: Novo fiado
# no topo de Clientes, botão Fiado no card, detalhe do cliente e
# Acesso rápido da Início), abre o diálogo dedicado em vez do genérico.
_rep162(
    """    if (context.mounted) {
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(
        content: Text('Fiado de ${money.format(value)} para ${store.customerName(customer!)} salvo.')));
      final matches = store.customers.where((c) => c.id == customer);
      if (matches.isNotEmpty) {
        await _shareTextDialog(context, 'Venda do dia',
            _saleText(store, matches.first, debt),
            phone: matches.first.phone);
      }
    }""",
    """    if (context.mounted) {
      final matches = store.customers.where((c) => c.id == customer);
      if (matches.isNotEmpty) {
        await _showSaleMessageDialog(context, store, matches.first, debt);
      }
    }""",
    "diálogo da compra ao salvar o fiado",
)

# Botão permanente no detalhe do cliente para reenviar a mensagem da
# última compra a qualquer momento, sem precisar lançar outra.
_rep162(
    """            OutlinedButton.icon(
              onPressed: () => _shareTextDialog(
                  context, 'Relatório de ${customer.name}',
                  _statementText(store, customer),
                  phone: customer.phone),
              icon: const Icon(Icons.send_outlined),
              label: const Text('Enviar relatório'),
            ),""",
    """            OutlinedButton.icon(
              onPressed: () => _shareTextDialog(
                  context, 'Relatório de ${customer.name}',
                  _statementText(store, customer),
                  phone: customer.phone),
              icon: const Icon(Icons.send_outlined),
              label: const Text('Enviar relatório'),
            ),
            OutlinedButton.icon(
              onPressed: debts.isEmpty
                  ? null
                  : () {
                      final sorted = [...debts]..sort((a, b) =>
                          (a.purchaseDate ?? a.due)
                              .compareTo(b.purchaseDate ?? b.due));
                      _showSaleMessageDialog(
                          context, store, customer, sorted.last);
                    },
              icon: const Icon(Icons.chat_outlined),
              label: const Text('Mensagem da última compra'),
            ),""",
    "botão Mensagem da última compra no detalhe",
)

# Conferências finais e versão 1.6.2 sincronizada.
for _needle162 in ("Compra registrada", "Enviar no WhatsApp",
                   "Mensagem da última compra", "Saldo total em aberto",
                   "Vencimento:", "_showSaleMessageDialog"):
    if _needle162 not in s:
        raise SystemExit(f"Melhoria não localizada (1.6.2): {_needle162}")
if "'Venda do dia'" in s:
    raise SystemExit("Diálogo genérico da venda do dia ainda presente (1.6.2).")
if "'1.6.1'" not in s:
    raise SystemExit("Rótulo de versão não localizado (1.6.2).")
s = s.replace("'1.6.1'", "'1.6.2'")
_pubspec_162 = Path("pubspec.yaml")
_p162 = _pubspec_162.read_text()
if "version: 1.6.1+23" not in _p162:
    raise SystemExit("Versão do pubspec não localizada (1.6.2).")
_pubspec_162.write_text(_p162.replace("version: 1.6.1+23", "version: 1.6.2+24", 1))

main.write_text(s)
print("Versão 1.6.2: mensagem da compra do dia óbvia, completa e "
      "reenviável pelo detalhe do cliente.")


# --- 1.7.0: novo visual moderno do app inteiro.
# Só apresentação: nenhum dado, formato de armazenamento ou fluxo muda.
# Identidade verde consistente, fundo claro esverdeado, cards brancos
# com borda suave, cantos arredondados e sombra leve, campos com borda
# e foco verde, botões grandes, pílulas de status, avatar com inicial
# e estados vazios amigáveis. Todas as ações existentes continuam nos
# mesmos lugares.
def _rep170(old, new, label):
    global s
    if old not in s:
        raise SystemExit(f"Trecho não localizado (1.7.0): {label}")
    s = s.replace(old, new, 1)


def _rep_all170(old, new, label):
    global s
    if old not in s:
        raise SystemExit(f"Trecho não localizado (1.7.0): {label}")
    s = s.replace(old, new)


# Componentes visuais compartilhados: cores da marca, pílula de status,
# avatar com a inicial do cliente, ícone em círculo suave e estado vazio.
_rep170(
    """Widget _statusSquare(Color color) => Container(
      width: 10,
      height: 10,
      decoration: BoxDecoration(
          color: color, borderRadius: BorderRadius.circular(2)),
    );""",
    """Widget _statusSquare(Color color) => Container(
      width: 10,
      height: 10,
      decoration: BoxDecoration(
          color: color, borderRadius: BorderRadius.circular(2)),
    );

/// Cores da identidade do Fiado Livre (1.7.0).
const Color _brandGreen = Color(0xFF0B7A3E);
const Color _brandDark = Color(0xFF065F2E);
const Color _brandLight = Color(0xFFE3F4E8);
const Color _ink = Color(0xFF17251B);
const Color _muted = Color(0xFF5F7263);
const Color _line = Color(0xFFDCE8DC);

/// Pílula de status legível: fundo suave na cor do status, ponto e texto.
/// Sobre o verde do dashboard usa [onDark] para ficar branca translúcida.
Widget _statusPill(String label, Color color, {bool onDark = false}) =>
    Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
      decoration: BoxDecoration(
        color: onDark ? Colors.white.withOpacity(.20) : color.withOpacity(.12),
        borderRadius: BorderRadius.circular(999),
        border: Border.all(
            color: onDark ? Colors.white38 : color.withOpacity(.35)),
      ),
      child: Row(mainAxisSize: MainAxisSize.min, children: [
        Container(
          width: 8,
          height: 8,
          decoration: BoxDecoration(
              color: onDark ? Colors.white : color, shape: BoxShape.circle),
        ),
        const SizedBox(width: 6),
        ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 230),
          child: Text(label,
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
              style: TextStyle(
                  fontSize: 12.5,
                  fontWeight: FontWeight.w700,
                  color: onDark ? Colors.white : color)),
        ),
      ]),
    );

/// Avatar redondo com a inicial do nome, na cor do status do cliente.
Widget _initialAvatar(String name, Color color, {double radius = 25}) {
  final trimmed = name.trim();
  final initial = trimmed.isEmpty ? '?' : trimmed[0].toUpperCase();
  return CircleAvatar(
    radius: radius,
    backgroundColor: color.withOpacity(.14),
    child: Text(initial,
        style: TextStyle(
            fontSize: radius * .8,
            fontWeight: FontWeight.w800,
            color: color)),
  );
}

/// Ícone dentro de círculo suave, para listas e atalhos.
Widget _softIconCircle(IconData icon, Color color, {double radius = 24}) =>
    CircleAvatar(
      radius: radius,
      backgroundColor: color.withOpacity(.12),
      child: Icon(icon, color: color, size: radius),
    );

/// Estado vazio amigável: ícone em círculo, título e orientação curta.
Widget _emptyState(IconData icon, String title, String subtitle) => Padding(
      padding: const EdgeInsets.symmetric(horizontal: 32, vertical: 36),
      child: Column(mainAxisSize: MainAxisSize.min, children: [
        _softIconCircle(icon, _brandGreen, radius: 34),
        const SizedBox(height: 16),
        Text(title,
            textAlign: TextAlign.center,
            style: const TextStyle(
                fontSize: 18, fontWeight: FontWeight.w800, color: _ink)),
        const SizedBox(height: 6),
        Text(subtitle,
            textAlign: TextAlign.center,
            style: const TextStyle(fontSize: 14, color: _muted, height: 1.35)),
      ]),
    );""",
    "componentes visuais compartilhados",
)

# Tema completo novo: substitui o ThemeData inteiro de uma vez.
_theme170 = """    theme: ThemeData(
      colorScheme: ColorScheme.fromSeed(
        seedColor: _brandGreen,
        brightness: Brightness.light,
      ).copyWith(
        primary: _brandGreen,
        onPrimary: Colors.white,
        primaryContainer: _brandLight,
        onPrimaryContainer: _brandDark,
        secondary: const Color(0xFF00897B),
        onSecondary: Colors.white,
        surface: Colors.white,
        onSurface: _ink,
        surfaceContainerHighest: const Color(0xFFEAF3EC),
        outline: _line,
        error: _statusRed,
      ),
      useMaterial3: true,
      scaffoldBackgroundColor: const Color(0xFFF2F7F2),
      textTheme: const TextTheme(
        titleLarge: TextStyle(
            fontSize: 22, fontWeight: FontWeight.w800, color: _ink),
        titleMedium: TextStyle(
            fontSize: 17, fontWeight: FontWeight.w700, color: _ink),
        bodyLarge: TextStyle(fontSize: 16, color: _ink, height: 1.35),
        bodyMedium: TextStyle(fontSize: 14.5, color: _ink, height: 1.35),
        bodySmall: TextStyle(fontSize: 12.5, color: _muted, height: 1.3),
        labelLarge: TextStyle(fontSize: 15, fontWeight: FontWeight.w700),
      ),
      appBarTheme: const AppBarTheme(
        backgroundColor: Color(0xFFF2F7F2),
        foregroundColor: _ink,
        surfaceTintColor: Colors.transparent,
        elevation: 0,
        scrolledUnderElevation: 0,
        centerTitle: false,
        titleTextStyle: TextStyle(
            fontSize: 23,
            fontWeight: FontWeight.w800,
            color: _ink,
            letterSpacing: -0.5),
        iconTheme: IconThemeData(color: _brandDark, size: 26),
        actionsIconTheme: IconThemeData(color: _brandDark, size: 24),
      ),
      cardTheme: CardThemeData(
        color: Colors.white,
        surfaceTintColor: Colors.transparent,
        elevation: 1.5,
        shadowColor: const Color(0xFF0B7A3E).withOpacity(.14),
        margin: const EdgeInsets.only(bottom: 12),
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(20),
          side: const BorderSide(color: _line),
        ),
      ),
      inputDecorationTheme: InputDecorationTheme(
        filled: true,
        fillColor: Colors.white,
        contentPadding:
            const EdgeInsets.symmetric(horizontal: 16, vertical: 16),
        labelStyle: const TextStyle(color: _muted, fontWeight: FontWeight.w600),
        hintStyle: const TextStyle(color: Color(0xFF93A696)),
        prefixIconColor: _brandGreen,
        border: OutlineInputBorder(
          borderRadius: BorderRadius.circular(16),
          borderSide: const BorderSide(color: _line),
        ),
        enabledBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(16),
          borderSide: const BorderSide(color: _line),
        ),
        focusedBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(16),
          borderSide: const BorderSide(color: _brandGreen, width: 2),
        ),
        errorBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(16),
          borderSide: const BorderSide(color: _statusRed),
        ),
        focusedErrorBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(16),
          borderSide: const BorderSide(color: _statusRed, width: 2),
        ),
      ),
      filledButtonTheme: FilledButtonThemeData(
        style: FilledButton.styleFrom(
          backgroundColor: _brandGreen,
          foregroundColor: Colors.white,
          minimumSize: const Size(0, 52),
          padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 14),
          textStyle: const TextStyle(fontSize: 16, fontWeight: FontWeight.w700),
          shape: RoundedRectangleBorder(
              borderRadius: BorderRadius.circular(16)),
        ),
      ),
      outlinedButtonTheme: OutlinedButtonThemeData(
        style: OutlinedButton.styleFrom(
          backgroundColor: Colors.white,
          foregroundColor: _brandDark,
          minimumSize: const Size(0, 52),
          padding: const EdgeInsets.symmetric(horizontal: 18, vertical: 14),
          textStyle: const TextStyle(fontSize: 15, fontWeight: FontWeight.w600),
          side: const BorderSide(color: Color(0xFFB9D8C2)),
          shape: RoundedRectangleBorder(
              borderRadius: BorderRadius.circular(16)),
        ),
      ),
      textButtonTheme: TextButtonThemeData(
        style: TextButton.styleFrom(
          foregroundColor: _brandDark,
          minimumSize: const Size(0, 48),
          padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
          textStyle: const TextStyle(fontSize: 15, fontWeight: FontWeight.w600),
          shape: RoundedRectangleBorder(
              borderRadius: BorderRadius.circular(12)),
        ),
      ),
      chipTheme: ChipThemeData(
        backgroundColor: Colors.white,
        selectedColor: _brandLight,
        checkmarkColor: _brandDark,
        side: const BorderSide(color: _line),
        shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(999)),
        labelStyle: const TextStyle(fontWeight: FontWeight.w600, color: _ink),
        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
      ),
      navigationBarTheme: NavigationBarThemeData(
        backgroundColor: Colors.white,
        surfaceTintColor: Colors.transparent,
        indicatorColor: _brandLight,
        height: 74,
        elevation: 4,
        shadowColor: const Color(0xFF0B7A3E).withOpacity(.16),
        iconTheme: WidgetStateProperty.resolveWith(
          (states) => IconThemeData(
            size: 26,
            color: states.contains(WidgetState.selected)
                ? _brandDark
                : _muted,
          ),
        ),
        labelTextStyle: WidgetStateProperty.resolveWith(
          (states) => TextStyle(
            fontSize: 13,
            fontWeight: states.contains(WidgetState.selected)
                ? FontWeight.w800
                : FontWeight.w600,
            color: states.contains(WidgetState.selected)
                ? _brandDark
                : _muted,
          ),
        ),
      ),
      dialogTheme: DialogThemeData(
        backgroundColor: Colors.white,
        surfaceTintColor: Colors.transparent,
        shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(24)),
        titleTextStyle: const TextStyle(
            fontSize: 20, fontWeight: FontWeight.w800, color: _ink),
        contentTextStyle:
            const TextStyle(fontSize: 15, color: _ink, height: 1.4),
        actionsPadding: const EdgeInsets.fromLTRB(16, 0, 16, 16),
        insetPadding: const EdgeInsets.symmetric(horizontal: 20, vertical: 24),
      ),
      bottomSheetTheme: const BottomSheetThemeData(
        backgroundColor: Colors.white,
        surfaceTintColor: Colors.transparent,
        showDragHandle: true,
        dragHandleColor: Color(0xFFB9D8C2),
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.vertical(top: Radius.circular(24)),
        ),
      ),
      snackBarTheme: SnackBarThemeData(
        backgroundColor: _brandDark,
        contentTextStyle: const TextStyle(
            color: Colors.white, fontSize: 15, fontWeight: FontWeight.w600),
        behavior: SnackBarBehavior.floating,
        insetPadding: const EdgeInsets.fromLTRB(16, 0, 16, 16),
        shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(14)),
      ),
      listTileTheme: const ListTileThemeData(
        iconColor: _brandGreen,
        textColor: _ink,
        contentPadding: EdgeInsets.symmetric(horizontal: 16, vertical: 8),
        titleTextStyle:
            TextStyle(fontSize: 16, fontWeight: FontWeight.w600, color: _ink),
        subtitleTextStyle: TextStyle(fontSize: 13.5, color: _muted),
        shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.all(Radius.circular(20))),
      ),
      segmentedButtonTheme: SegmentedButtonThemeData(
        style: SegmentedButton.styleFrom(
          backgroundColor: Colors.white,
          foregroundColor: _muted,
          selectedBackgroundColor: _brandLight,
          selectedForegroundColor: _brandDark,
          side: const BorderSide(color: _line),
          minimumSize: const Size(0, 50),
          textStyle: const TextStyle(fontSize: 15, fontWeight: FontWeight.w700),
          shape: RoundedRectangleBorder(
              borderRadius: BorderRadius.circular(14)),
        ),
      ),
      floatingActionButtonTheme: const FloatingActionButtonThemeData(
        backgroundColor: _brandGreen,
        foregroundColor: Colors.white,
        extendedTextStyle:
            TextStyle(fontSize: 16, fontWeight: FontWeight.w700),
        extendedPadding: EdgeInsets.symmetric(horizontal: 22, vertical: 16),
        shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.all(Radius.circular(18))),
      ),
      dividerTheme: const DividerThemeData(
        color: _line,
        thickness: 1,
        space: 1,
      ),
      progressIndicatorTheme:
          const ProgressIndicatorThemeData(color: _brandGreen),
      popupMenuTheme: PopupMenuThemeData(
        color: Colors.white,
        surfaceTintColor: Colors.transparent,
        shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(16)),
      ),
      datePickerTheme: DatePickerThemeData(
        backgroundColor: Colors.white,
        surfaceTintColor: Colors.transparent,
        headerBackgroundColor: _brandLight,
        headerForegroundColor: _brandDark,
        shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(24)),
      ),
    ),
    home:"""
_s170, _n170 = re.subn(
    r"    theme: ThemeData\(.*?\n    \),\n    home:",
    lambda _m: _theme170,
    s,
    count=1,
    flags=re.DOTALL,
)
if _n170 != 1:
    raise SystemExit("Tema atual não localizado (1.7.0).")
s = _s170

# Barra superior limpa: globo e informações em círculos suaves bem
# visíveis; barra inferior com ícone preenchido na aba ativa.
_rep170(
    """            IconButton(
              tooltip: 'Site e ajuda',
              onPressed: () => _showSiteMenu(context),
              icon: const Icon(Icons.language, color: Color(0xFF138442)),
            ),
            IconButton(onPressed: () => _showAbout(context), icon: const Icon(Icons.info_outline)),""",
    """            IconButton(
              tooltip: 'Site e ajuda',
              onPressed: () => _showSiteMenu(context),
              icon: const CircleAvatar(
                radius: 19,
                backgroundColor: _brandLight,
                child: Icon(Icons.language, size: 21, color: _brandDark),
              ),
            ),
            IconButton(
              tooltip: 'Sobre o app',
              onPressed: () => _showAbout(context),
              icon: const CircleAvatar(
                radius: 19,
                backgroundColor: Colors.white,
                child: Icon(Icons.info_outline, size: 21, color: _muted),
              ),
            ),
            const SizedBox(width: 6),""",
    "globo e informações na barra superior",
)
_rep170(
    "NavigationDestination(icon: Icon(Icons.people_outline), label: 'Clientes'),",
    "NavigationDestination(icon: Icon(Icons.people_outline), selectedIcon: Icon(Icons.people), label: 'Clientes'),",
    "ícone ativo de Clientes",
)
_rep170(
    "NavigationDestination(icon: Icon(Icons.calculate_outlined), label: 'Gestão'),",
    "NavigationDestination(icon: Icon(Icons.calculate_outlined), selectedIcon: Icon(Icons.calculate), label: 'Gestão'),",
    "ícone ativo de Gestão",
)
_rep170(
    "icon: const Icon(Icons.add), label: const Text('Venda'))",
    "icon: const Icon(Icons.add), label: const Text('Lançar venda'))",
    "botão flutuante de venda",
)

# Dashboard da Início e cabeçalho de Vendas: verde mais profundo,
# cantos maiores e sombra; valores principais maiores.
_rep_all170(
    "colors: [Color(0xFF087B39), Color(0xFF20B85A)]",
    "begin: Alignment.topLeft, end: Alignment.bottomRight, "
    "colors: [Color(0xFF055C2B), Color(0xFF0E9F4E)]",
    "gradiente verde principal",
)
_rep170(
    """      Container(padding: const EdgeInsets.all(20), decoration: BoxDecoration(
        gradient: const LinearGradient(begin: Alignment.topLeft, end: Alignment.bottomRight, colors: [Color(0xFF055C2B), Color(0xFF0E9F4E)]),
        borderRadius: BorderRadius.circular(22)),""",
    """      Container(padding: const EdgeInsets.all(20), decoration: BoxDecoration(
        gradient: const LinearGradient(begin: Alignment.topLeft, end: Alignment.bottomRight, colors: [Color(0xFF055C2B), Color(0xFF0E9F4E)]),
        borderRadius: BorderRadius.circular(28),
        boxShadow: [BoxShadow(color: Color(0xFF065F2E).withOpacity(.28), blurRadius: 18, offset: const Offset(0, 8))]),""",
    "caixa do dashboard",
)
_rep_all170(
    "style: const TextStyle(color: Colors.white, fontSize: 30,",
    "style: const TextStyle(color: Colors.white, fontSize: 34,",
    "valores principais do dashboard",
)

# Grade de indicadores: ícone em círculo colorido, borda translúcida.
_rep170(
    """Widget _dashItem(String label, String value, IconData icon,
        {required VoidCallback onTap, Color accent = Colors.white}) =>
    Material(
      color: Colors.white.withOpacity(.16),
      borderRadius: BorderRadius.circular(16),
      child: InkWell(
        borderRadius: BorderRadius.circular(16),
        onTap: onTap,
        child: Padding(
          padding: const EdgeInsets.all(12),
          child:
              Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Row(children: [
              Container(
                width: 30,
                height: 30,
                decoration: BoxDecoration(
                    color: accent,
                    borderRadius: BorderRadius.circular(8)),
                child: Icon(icon, color: Colors.white, size: 18),
              ),
              const Spacer(),
              const Icon(Icons.chevron_right,
                  size: 18, color: Colors.white70),
            ]),
            const SizedBox(height: 8),
            Text(value,
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: const TextStyle(color: Colors.white, fontSize: 17,
                    fontWeight: FontWeight.bold)),
            const SizedBox(height: 2),
            Text(label,
                style: const TextStyle(color: Colors.white70, fontSize: 12)),
          ]),
        ),
      ),
    );""",
    """Widget _dashItem(String label, String value, IconData icon,
        {required VoidCallback onTap, Color accent = Colors.white}) =>
    Container(
      decoration: BoxDecoration(
        color: Colors.white.withOpacity(.16),
        borderRadius: BorderRadius.circular(18),
        border: Border.all(color: Colors.white.withOpacity(.22)),
      ),
      child: Material(
        color: Colors.transparent,
        borderRadius: BorderRadius.circular(18),
        child: InkWell(
          borderRadius: BorderRadius.circular(18),
          onTap: onTap,
          child: Padding(
            padding: const EdgeInsets.all(14),
            child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(children: [
                    CircleAvatar(
                      radius: 17,
                      backgroundColor: accent,
                      child: Icon(icon, color: Colors.white, size: 19),
                    ),
                    const Spacer(),
                    const Icon(Icons.chevron_right,
                        size: 18, color: Colors.white70),
                  ]),
                  const SizedBox(height: 10),
                  Text(value,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: const TextStyle(
                          color: Colors.white,
                          fontSize: 18,
                          fontWeight: FontWeight.w800)),
                  const SizedBox(height: 2),
                  Text(label,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: const TextStyle(
                          color: Colors.white70, fontSize: 12.5)),
                ]),
          ),
        ),
      ),
    );""",
    "indicadores do dashboard",
)

# Aviso de backup com ícone em círculo e título em destaque.
_rep170(
    """        Card(color: const Color(0xFFFFF4E0), child: ListTile(
          leading: const Icon(Icons.backup_outlined, color: Colors.orange),
          title: Text(store.lastBackupAt == null""",
    """        Card(color: const Color(0xFFFFF4E0), child: ListTile(
          leading: _softIconCircle(
              Icons.backup_outlined, const Color(0xFFEF6C00)),
          title: Text(store.lastBackupAt == null""",
    "aviso de backup",
)
_rep170(
    "const Text('Acesso rápido', style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold)),",
    "const Text('Acesso rápido', style: TextStyle(fontSize: 20, fontWeight: FontWeight.w800, color: _ink)),",
    "título Acesso rápido",
)

# Atalhos da Início: card branco com ícone em círculo e seta suave.
_rep170(
    """Widget _actionTile(BuildContext context, IconData icon, String title, String subtitle, VoidCallback action) =>
  Card(color: Colors.white, child: ListTile(leading: CircleAvatar(backgroundColor: const Color(0xFFE6F5EA),
    child: Icon(icon, color: const Color(0xFF138442))), title: Text(title, style: const TextStyle(fontWeight: FontWeight.w600)),
    subtitle: Text(subtitle), trailing: const Icon(Icons.chevron_right), onTap: action));""",
    """Widget _actionTile(BuildContext context, IconData icon, String title, String subtitle, VoidCallback action) =>
  Card(
    color: Colors.white,
    child: ListTile(
      contentPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 10),
      leading: _softIconCircle(icon, _brandGreen),
      title: Text(title,
          style: const TextStyle(
              fontSize: 16.5, fontWeight: FontWeight.w700, color: _ink)),
      subtitle: Text(subtitle),
      trailing: const CircleAvatar(
        radius: 15,
        backgroundColor: Color(0xFFF2F7F2),
        child: Icon(Icons.chevron_right, size: 18, color: _muted),
      ),
      onTap: action,
    ),
  );""",
    "atalhos da Início",
)

# Ações do card de cliente: botões claros em caixas suaves coloridas,
# alvo de toque maior, sem esconder nenhuma ação.
_rep170(
    """Widget _cardAction(IconData icon, String label, VoidCallback? onPressed, {Color? color}) {
  final c = color ?? const Color(0xFF138442);
  return Expanded(child: InkWell(
    borderRadius: BorderRadius.circular(8),
    onTap: onPressed,
    child: Padding(
      padding: const EdgeInsets.symmetric(vertical: 8, horizontal: 2),
      child: Column(mainAxisSize: MainAxisSize.min, children: [
        Icon(icon, size: 22, color: onPressed == null ? Colors.black26 : c),
        const SizedBox(height: 3),
        Text(label, maxLines: 1, softWrap: false,
            style: TextStyle(fontSize: 11.5, fontWeight: FontWeight.w600,
                color: onPressed == null ? Colors.black26 : c)),
      ]),
    ),
  ));
}""",
    """Widget _cardAction(IconData icon, String label, VoidCallback? onPressed, {Color? color}) {
  final c = color ?? _brandGreen;
  final enabled = onPressed != null;
  return Expanded(
    child: Padding(
      padding: const EdgeInsets.symmetric(horizontal: 3, vertical: 10),
      child: Material(
        color: enabled ? c.withOpacity(.10) : const Color(0xFFF1F4F1),
        borderRadius: BorderRadius.circular(14),
        child: InkWell(
          borderRadius: BorderRadius.circular(14),
          onTap: onPressed,
          child: Padding(
            padding: const EdgeInsets.symmetric(vertical: 9, horizontal: 2),
            child: Column(mainAxisSize: MainAxisSize.min, children: [
              Icon(icon, size: 22, color: enabled ? c : Colors.black26),
              const SizedBox(height: 4),
              Text(label,
                  maxLines: 1,
                  softWrap: false,
                  style: TextStyle(
                      fontSize: 12,
                      fontWeight: FontWeight.w700,
                      color: enabled ? c : Colors.black26)),
            ]),
          ),
        ),
      ),
    ),
  );
}""",
    "ações do card de cliente",
)

# Clientes: filtros em pílulas com ponto colorido e seleção clara.
_rep170(
    """  Widget _filterChip(String value, String label, [Color? color]) =>
      ChoiceChip(
        avatar: color == null ? null : _statusSquare(color),
        label: Text(label),
        selected: _filter == value,
        selectedColor: color?.withOpacity(.18),
        side: color == null ? null : BorderSide(color: color.withOpacity(.55)),
        onSelected: (_) => setState(() => _filter = value),
      );""",
    """  Widget _filterChip(String value, String label, [Color? color]) =>
      ChoiceChip(
        avatar: color == null
            ? null
            : Container(
                width: 9,
                height: 9,
                decoration:
                    BoxDecoration(color: color, shape: BoxShape.circle),
              ),
        label: Text(label),
        selected: _filter == value,
        selectedColor: (color ?? _brandGreen).withOpacity(.16),
        side: BorderSide(
            color: _filter == value
                ? (color ?? _brandGreen).withOpacity(.65)
                : _line),
        showCheckmark: false,
        onSelected: (_) => setState(() => _filter = value),
      );""",
    "filtros de clientes",
)

# Busca e ordenação em caixas brancas com borda, no padrão do tema.
_rep170(
    """      Padding(
          padding: const EdgeInsets.fromLTRB(12, 12, 12, 4),
          child: Row(children: [
            Expanded(
                child: TextField(
              controller: _search,
              onChanged: (_) => setState(() {}),
              decoration: InputDecoration(
                hintText: 'Buscar cliente',
                prefixIcon: const Icon(Icons.search),
                filled: true,
                fillColor: Colors.white,
                border:
                    OutlineInputBorder(borderRadius: BorderRadius.circular(12)),
              ),
            )),
            const SizedBox(width: 8),
            DropdownButton<String>(
              value: _sort,
              items: const [
                DropdownMenuItem(value: 'nome', child: Text('Nome')),
                DropdownMenuItem(value: 'saldo', child: Text('Maior saldo')),
                DropdownMenuItem(
                    value: 'vencimento', child: Text('Vencimento')),
              ],
              onChanged: (v) {
                if (v != null) setState(() => _sort = v);
              },
            ),
          ])),""",
    """      Padding(
          padding: const EdgeInsets.fromLTRB(16, 16, 16, 8),
          child: Row(children: [
            Expanded(
                child: TextField(
              controller: _search,
              onChanged: (_) => setState(() {}),
              decoration: const InputDecoration(
                hintText: 'Buscar cliente',
                prefixIcon: Icon(Icons.search),
              ),
            )),
            const SizedBox(width: 10),
            Container(
              height: 56,
              padding: const EdgeInsets.symmetric(horizontal: 12),
              decoration: BoxDecoration(
                color: Colors.white,
                borderRadius: BorderRadius.circular(16),
                border: Border.all(color: _line),
              ),
              child: DropdownButton<String>(
                value: _sort,
                underline: const SizedBox.shrink(),
                icon: const Icon(Icons.sort, color: _brandGreen),
                style: const TextStyle(
                    fontSize: 15,
                    fontWeight: FontWeight.w600,
                    color: _ink),
                items: const [
                  DropdownMenuItem(value: 'nome', child: Text('Nome')),
                  DropdownMenuItem(
                      value: 'saldo', child: Text('Maior saldo')),
                  DropdownMenuItem(
                      value: 'vencimento', child: Text('Vencimento')),
                ],
                onChanged: (v) {
                  if (v != null) setState(() => _sort = v);
                },
              ),
            ),
          ])),""",
    "busca e ordenação de clientes",
)

# Botões do topo: Cliente discreto, Novo fiado em destaque.
_rep170(
    """      Padding(
          padding: const EdgeInsets.fromLTRB(12, 4, 12, 4),
          child: Row(children: [
            Expanded(
                child: FilledButton.icon(
              onPressed: () => _addCustomer(context, store),
              icon: const Icon(Icons.person_add),
              label: const Text('Cliente'),
            )),""",
    """      Padding(
          padding: const EdgeInsets.fromLTRB(16, 4, 16, 8),
          child: Row(children: [
            Expanded(
                child: OutlinedButton.icon(
              onPressed: () => _addCustomer(context, store),
              icon: const Icon(Icons.person_add_alt),
              label: const Text('Cliente'),
            )),""",
    "botão Cliente",
)
_rep170(
    "padding: const EdgeInsets.fromLTRB(12, 2, 12, 4),",
    "padding: const EdgeInsets.fromLTRB(16, 2, 16, 8),",
    "espaço dos filtros",
)

# Estado vazio de clientes amigável.
_rep170(
    """              ? Center(
                  child: Text(store.customers.isEmpty
                      ? 'Nenhum cliente cadastrado. Toque em Cliente para começar.'
                      : 'Nenhum cliente nesse filtro ou busca.'))""",
    """              ? Center(
                  child: store.customers.isEmpty
                      ? _emptyState(Icons.people_outline,
                          'Nenhum cliente ainda',
                          'Toque em Cliente para cadastrar o primeiro e começar a lançar fiados.')
                      : _emptyState(Icons.search_off_outlined,
                          'Nada por aqui',
                          'Nenhum cliente nesse filtro ou busca. Tente outro nome ou limpe o filtro.'))""",
    "estado vazio de clientes",
)
_rep170(
    "padding: const EdgeInsets.all(12),\n                  children: groups.map((g) {",
    "padding: const EdgeInsets.fromLTRB(16, 4, 16, 16),\n                  children: groups.map((g) {",
    "espaço da lista de clientes",
)

# Card de cliente: avatar com inicial na cor do status, nome em
# destaque, pílula de status/vencimento e saldo grande à direita.
_rep170(
    """                          InkWell(
                            borderRadius: const BorderRadius.vertical(
                                top: Radius.circular(12)),
                            onTap: () =>
                                _openCustomerDetail(context, store, c),
                            child: Padding(
                              padding:
                                  const EdgeInsets.fromLTRB(16, 14, 16, 8),
                              child: Row(children: [
                                Expanded(
                                    child: Column(
                                        crossAxisAlignment:
                                            CrossAxisAlignment.start,
                                        children: [
                                      Text(c.name,
                                          maxLines: 1,
                                          overflow: TextOverflow.ellipsis,
                                          style: const TextStyle(
                                              fontSize: 17,
                                              fontWeight: FontWeight.w600)),
                                      const SizedBox(height: 3),
                                      Row(children: [
                                        _statusSquare(color),
                                        const SizedBox(width: 5),
                                        Expanded(
                                            child: Text(statusLine,
                                                maxLines: 1,
                                                overflow:
                                                    TextOverflow.ellipsis,
                                                style: TextStyle(
                                                    fontSize: 13,
                                                    fontWeight:
                                                        FontWeight.w600,
                                                    color: color))),
                                      ]),
                                    ])),
                                const SizedBox(width: 12),
                                Column(
                                    crossAxisAlignment: CrossAxisAlignment.end,
                                    children: [
                                      const Text('Saldo',
                                          style: TextStyle(
                                              color: Colors.black54,
                                              fontSize: 12)),
                                      Text(money.format(balance),
                                          maxLines: 1,
                                          softWrap: false,
                                          style: TextStyle(
                                              fontSize: 17,
                                              fontWeight: FontWeight.bold,
                                              color: settled
                                                  ? _statusGrey
                                                  : color)),
                                    ]),
                              ]),
                            ),
                          ),""",
    """                          InkWell(
                            borderRadius: const BorderRadius.vertical(
                                top: Radius.circular(20)),
                            onTap: () =>
                                _openCustomerDetail(context, store, c),
                            child: Padding(
                              padding:
                                  const EdgeInsets.fromLTRB(16, 16, 16, 10),
                              child: Row(children: [
                                _initialAvatar(c.name, color),
                                const SizedBox(width: 12),
                                Expanded(
                                    child: Column(
                                        crossAxisAlignment:
                                            CrossAxisAlignment.start,
                                        children: [
                                      Text(c.name,
                                          maxLines: 1,
                                          overflow: TextOverflow.ellipsis,
                                          style: const TextStyle(
                                              fontSize: 18,
                                              fontWeight: FontWeight.w800,
                                              color: _ink)),
                                      const SizedBox(height: 6),
                                      Align(
                                        alignment: Alignment.centerLeft,
                                        child: _statusPill(statusLine, color),
                                      ),
                                    ])),
                                const SizedBox(width: 12),
                                Column(
                                    crossAxisAlignment: CrossAxisAlignment.end,
                                    children: [
                                      const Text('Saldo em aberto',
                                          style: TextStyle(
                                              color: _muted, fontSize: 11.5)),
                                      const SizedBox(height: 2),
                                      Text(money.format(balance),
                                          maxLines: 1,
                                          softWrap: false,
                                          style: TextStyle(
                                              fontSize: 19,
                                              fontWeight: FontWeight.w800,
                                              color: settled
                                                  ? _statusGrey
                                                  : color)),
                                    ]),
                              ]),
                            ),
                          ),""",
    "card de cliente",
)

# Detalhe do cliente: cabeçalho verde com avatar, saldo grande,
# pílula de status e WhatsApp — o essencial sem rolar a tela.
_rep170(
    """        body: ListView(padding: const EdgeInsets.all(16), children: [
          Text(customer.phone.isEmpty ? 'Sem WhatsApp cadastrado' : customer.phone,
              style: const TextStyle(color: Colors.black54)),
          const SizedBox(height: 8),
          Row(children: [
            _statusSquare(_statusColor(detailStatus)),
            const SizedBox(width: 8),
            Expanded(
              child: Text('Saldo em aberto: ${money.format(balance)}',
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: TextStyle(
                      fontSize: 22,
                      fontWeight: FontWeight.bold,
                      color: _statusColor(detailStatus))),
            ),
          ]),
          const SizedBox(height: 14),""",
    """        body: ListView(padding: const EdgeInsets.all(16), children: [
          Container(
            padding: const EdgeInsets.all(18),
            decoration: BoxDecoration(
              gradient: const LinearGradient(
                  begin: Alignment.topLeft,
                  end: Alignment.bottomRight,
                  colors: [Color(0xFF055C2B), Color(0xFF0E9F4E)]),
              borderRadius: BorderRadius.circular(24),
              boxShadow: [
                BoxShadow(
                    color: const Color(0xFF065F2E).withOpacity(.28),
                    blurRadius: 16,
                    offset: const Offset(0, 7))
              ],
            ),
            child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(children: [
                    CircleAvatar(
                      radius: 26,
                      backgroundColor: Colors.white.withOpacity(.22),
                      child: Text(
                          customer.name.trim().isEmpty
                              ? '?'
                              : customer.name.trim()[0].toUpperCase(),
                          style: const TextStyle(
                              fontSize: 22,
                              fontWeight: FontWeight.w800,
                              color: Colors.white)),
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(customer.name,
                                maxLines: 1,
                                overflow: TextOverflow.ellipsis,
                                style: const TextStyle(
                                    fontSize: 19,
                                    fontWeight: FontWeight.w800,
                                    color: Colors.white)),
                            const SizedBox(height: 3),
                            Row(children: [
                              const Icon(Icons.chat_outlined,
                                  size: 15, color: Colors.white70),
                              const SizedBox(width: 5),
                              Expanded(
                                child: Text(
                                    customer.phone.isEmpty
                                        ? 'Sem WhatsApp cadastrado'
                                        : customer.phone,
                                    maxLines: 1,
                                    overflow: TextOverflow.ellipsis,
                                    style: const TextStyle(
                                        color: Colors.white70,
                                        fontSize: 13.5)),
                              ),
                            ]),
                          ]),
                    ),
                  ]),
                  const SizedBox(height: 16),
                  const Text('SALDO EM ABERTO',
                      style: TextStyle(
                          color: Colors.white70,
                          fontSize: 12,
                          letterSpacing: 1.2,
                          fontWeight: FontWeight.w700)),
                  const SizedBox(height: 4),
                  Row(children: [
                    Expanded(
                      child: Text(money.format(balance),
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: const TextStyle(
                              fontSize: 32,
                              fontWeight: FontWeight.w800,
                              color: Colors.white)),
                    ),
                    _statusPill(
                        detailStatus == 'Vencido'
                            ? 'Atrasado'
                            : detailStatus,
                        _statusColor(detailStatus),
                        onDark: true),
                  ]),
                ]),
          ),
          const SizedBox(height: 16),""",
    "cabeçalho do detalhe do cliente",
)
_rep170(
    "const Text('Compras e pagamentos', style: TextStyle(fontSize: 17, fontWeight: FontWeight.bold)),",
    "const Text('Compras e pagamentos', style: TextStyle(fontSize: 19, fontWeight: FontWeight.w800, color: _ink)),",
    "título compras e pagamentos",
)
_rep170(
    "if (debts.isEmpty) const Text('Nenhum fiado lançado para este cliente.'),",
    """if (debts.isEmpty)
            _emptyState(Icons.receipt_long_outlined, 'Nenhum fiado ainda',
                'Toque em Adicionar fiado para lançar a primeira compra deste cliente.'),""",
    "estado vazio do detalhe",
)

# Cada compra no detalhe: descrição e valor em destaque, pílula de
# status e vencimento/saldo em linha própria.
_rep170(
    """            return Card(color: Colors.white, child: Padding(
              padding: const EdgeInsets.all(12),
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Row(children: [
                  Expanded(child: Text(d.description,
                      style: const TextStyle(fontWeight: FontWeight.w600))),
                  Text(money.format(d.amount),
                      style: const TextStyle(fontWeight: FontWeight.w600)),
                ]),
                const SizedBox(height: 4),
                Row(children: [
                  _statusSquare(_statusColor(d.status)),
                  const SizedBox(width: 6),
                  Expanded(
                    child: Text(
                        '${d.status == 'Vencido' ? 'Atrasado' : d.status}'
                        ' • Vence ${dates.format(d.due)}'
                        '${d.balance > 0 ? ' • Saldo ${money.format(d.balance)}' : ''}',
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: TextStyle(
                            color: _statusColor(d.status),
                            fontSize: 13,
                            fontWeight: FontWeight.w600)),
                  ),
                ]),""",
    """            return Card(color: Colors.white, child: Padding(
              padding: const EdgeInsets.fromLTRB(16, 14, 16, 8),
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Row(children: [
                  Expanded(child: Text(d.description,
                      maxLines: 2,
                      overflow: TextOverflow.ellipsis,
                      style: const TextStyle(
                          fontSize: 16,
                          fontWeight: FontWeight.w700,
                          color: _ink))),
                  const SizedBox(width: 12),
                  Text(money.format(d.amount),
                      maxLines: 1,
                      softWrap: false,
                      style: const TextStyle(
                          fontSize: 16,
                          fontWeight: FontWeight.w800,
                          color: _ink)),
                ]),
                const SizedBox(height: 8),
                Row(children: [
                  _statusPill(
                      d.status == 'Vencido' ? 'Atrasado' : d.status,
                      _statusColor(d.status)),
                  const SizedBox(width: 8),
                  Expanded(
                    child: Text(
                        'Vence ${dates.format(d.due)}'
                        '${d.balance > 0 ? ' • Saldo ${money.format(d.balance)}' : ''}',
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: const TextStyle(
                            color: _muted,
                            fontSize: 13,
                            fontWeight: FontWeight.w600)),
                  ),
                ]),
                const SizedBox(height: 4),""",
    "card de compra no detalhe",
)

# Gestão: títulos de seção com barrinha verde e hierarquia clara.
_rep170(
    """  Widget _sectionTitle(String title) => Padding(
    padding: const EdgeInsets.only(top: 22, bottom: 10),
    child: Text(title, style: const TextStyle(fontSize: 20, fontWeight: FontWeight.bold)),
  );""",
    """  Widget _sectionTitle(String title) => Padding(
        padding: const EdgeInsets.only(top: 26, bottom: 12),
        child: Row(children: [
          Container(
            width: 5,
            height: 24,
            decoration: BoxDecoration(
                color: _brandGreen,
                borderRadius: BorderRadius.circular(3)),
          ),
          const SizedBox(width: 10),
          Expanded(
            child: Text(title,
                style: const TextStyle(
                    fontSize: 20,
                    fontWeight: FontWeight.w800,
                    color: _ink)),
          ),
        ]),
      );""",
    "títulos de seção da Gestão",
)

# Card Estabelecimento e Pix: respiro maior e ícone em círculo.
_rep170(
    """        child: Padding(
          padding: const EdgeInsets.all(14),
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            const Row(children: [
              Icon(Icons.pix, color: Color(0xFF176B37)),
              SizedBox(width: 8),
              Text('Estabelecimento e Pix',
                  style: TextStyle(fontSize: 19, fontWeight: FontWeight.bold)),
            ]),""",
    """        child: Padding(
          padding: const EdgeInsets.all(18),
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Row(children: [
              _softIconCircle(Icons.pix, _brandDark),
              const SizedBox(width: 12),
              const Expanded(
                child: Text('Estabelecimento e Pix',
                    style: TextStyle(
                        fontSize: 20,
                        fontWeight: FontWeight.w800,
                        color: _ink)),
              ),
            ]),""",
    "card Estabelecimento e Pix",
)
_rep170(
    """              decoration: InputDecoration(
                labelText: 'Nome do estabelecimento',
                hintText: 'Ex.: Mercadinho do Zé',
                filled: true, fillColor: Colors.white,
                border: OutlineInputBorder(borderRadius: BorderRadius.circular(12)),
              ),""",
    """              decoration: const InputDecoration(
                labelText: 'Nome do estabelecimento',
                hintText: 'Ex.: Mercadinho do Zé',
                prefixIcon: Icon(Icons.storefront_outlined),
              ),""",
    "campo nome do estabelecimento",
)
_rep170(
    """              decoration: InputDecoration(
                labelText: 'Minha chave Pix',
                hintText: 'CPF, CNPJ, telefone, e-mail ou chave aleatória',
                filled: true, fillColor: Colors.white,
                border: OutlineInputBorder(borderRadius: BorderRadius.circular(12)),
              ),""",
    """              decoration: const InputDecoration(
                labelText: 'Minha chave Pix',
                hintText: 'CPF, CNPJ, telefone, e-mail ou chave aleatória',
                prefixIcon: Icon(Icons.pix),
              ),""",
    "campo chave Pix",
)

# Precificação: resultado em caixa verde com borda e preço maior;
# aviso em caixa laranja com borda; campos no padrão do tema.
_rep170(
    """  Widget _pricingWarning(String message) => Container(
        width: double.infinity,
        padding: const EdgeInsets.all(16),
        decoration: BoxDecoration(
            color: const Color(0xFFFFF3E0),
            borderRadius: BorderRadius.circular(18)),""",
    """  Widget _pricingWarning(String message) => Container(
        width: double.infinity,
        padding: const EdgeInsets.all(16),
        decoration: BoxDecoration(
            color: const Color(0xFFFFF3E0),
            borderRadius: BorderRadius.circular(20),
            border: Border.all(color: const Color(0xFFFFCC80))),""",
    "aviso da precificação",
)
_rep170(
    """        Container(
          padding: const EdgeInsets.all(18),
          decoration: BoxDecoration(
              color: const Color(0xFFE5F5E9),
              borderRadius: BorderRadius.circular(18)),""",
    """        Container(
          padding: const EdgeInsets.all(20),
          decoration: BoxDecoration(
              color: const Color(0xFFE5F5E9),
              borderRadius: BorderRadius.circular(22),
              border: Border.all(color: const Color(0xFFB9D8C2))),""",
    "resultado da precificação",
)
_rep170(
    """            const Text('PREÇO DE VENDA SUGERIDO',
                style: TextStyle(
                    color: Color(0xFF176B37), fontWeight: FontWeight.bold)),
            const SizedBox(height: 6),
            Text(money.format(priceCents / 100),
                style: const TextStyle(
                    fontSize: 30,
                    fontWeight: FontWeight.bold,
                    color: Color(0xFF176B37))),""",
    """            const Text('PREÇO DE VENDA SUGERIDO',
                style: TextStyle(
                    color: Color(0xFF176B37),
                    fontWeight: FontWeight.w800,
                    letterSpacing: 1)),
            const SizedBox(height: 6),
            Text(money.format(priceCents / 100),
                style: const TextStyle(
                    fontSize: 36,
                    fontWeight: FontWeight.w800,
                    color: Color(0xFF176B37))),""",
    "preço sugerido em destaque",
)
_rep170(
    """Widget _numberField(String label, TextEditingController c, [VoidCallback? changed]) => Padding(
  padding: const EdgeInsets.only(bottom: 10),
  child: TextField(controller: c, keyboardType: const TextInputType.numberWithOptions(decimal: true),
    decoration: InputDecoration(labelText: label, filled: true, fillColor: Colors.white,
      border: OutlineInputBorder(borderRadius: BorderRadius.circular(12))),
    onChanged: (_) => changed?.call()));""",
    """Widget _numberField(String label, TextEditingController c, [VoidCallback? changed]) => Padding(
  padding: const EdgeInsets.only(bottom: 12),
  child: TextField(controller: c, keyboardType: const TextInputType.numberWithOptions(decimal: true),
    decoration: InputDecoration(labelText: label),
    onChanged: (_) => changed?.call()));""",
    "campos numéricos da precificação",
)

# Vendas: cabeçalho verde com sombra e valor maior, total do período
# em destaque, ícone de venda em círculo e estado vazio amigável.
_rep170(
    """            Container(
              padding: const EdgeInsets.all(20),
              decoration: BoxDecoration(
                gradient: const LinearGradient(
                    begin: Alignment.topLeft, end: Alignment.bottomRight, colors: [Color(0xFF055C2B), Color(0xFF0E9F4E)]),
                borderRadius: BorderRadius.circular(22),
              ),""",
    """            Container(
              padding: const EdgeInsets.all(20),
              decoration: BoxDecoration(
                gradient: const LinearGradient(
                    begin: Alignment.topLeft, end: Alignment.bottomRight, colors: [Color(0xFF055C2B), Color(0xFF0E9F4E)]),
                borderRadius: BorderRadius.circular(28),
                boxShadow: [
                  BoxShadow(
                      color: const Color(0xFF065F2E).withOpacity(.28),
                      blurRadius: 18,
                      offset: const Offset(0, 8))
                ],
              ),""",
    "cabeçalho de Vendas",
)
_rep170(
    """                    Text(money.format(todayTotal),
                        style: const TextStyle(
                            color: Colors.white,
                            fontSize: 32,
                            fontWeight: FontWeight.bold)),""",
    """                    Text(money.format(todayTotal),
                        style: const TextStyle(
                            color: Colors.white,
                            fontSize: 36,
                            fontWeight: FontWeight.w800)),""",
    "valor das vendas de hoje",
)
_rep170(
    """                  Text(money.format(periodTotal),
                      maxLines: 1,
                      softWrap: false,
                      style: const TextStyle(
                          fontSize: 18,
                          fontWeight: FontWeight.bold,
                          color: Color(0xFF138442))),""",
    """                  Text(money.format(periodTotal),
                      maxLines: 1,
                      softWrap: false,
                      style: const TextStyle(
                          fontSize: 21,
                          fontWeight: FontWeight.w800,
                          color: _brandDark)),""",
    "total do período de vendas",
)
_rep170(
    """            if (periodSales.isEmpty)
              const Padding(
                padding: EdgeInsets.symmetric(vertical: 28),
                child: Center(
                  child: Text(
                      'Nenhuma venda neste período.\\nToque em Venda para lançar.',
                      textAlign: TextAlign.center,
                      style: TextStyle(color: Colors.black54)),
                ),
              )""",
    """            if (periodSales.isEmpty)
              _emptyState(Icons.point_of_sale_outlined,
                  'Nenhuma venda neste período',
                  'Toque em Venda para lançar o valor vendido e acompanhar o dia.')""",
    "estado vazio de Vendas",
)
_rep170(
    """                              Container(
                                width: 30,
                                height: 30,
                                decoration: BoxDecoration(
                                    color: const Color(0xFFE6F5EA),
                                    borderRadius: BorderRadius.circular(8)),
                                child: const Icon(
                                    Icons.point_of_sale_outlined,
                                    color: _statusGreen,
                                    size: 18),
                              ),""",
    """                              _softIconCircle(
                                  Icons.point_of_sale_outlined, _brandGreen,
                                  radius: 19),""",
    "ícone da venda lançada",
)

# Pagamentos recebidos: total em caixa verde e estado vazio amigável.
_rep170(
    """            body: entries.isEmpty && store.received <= 0
                ? const Center(
                    child: Text('Nenhum pagamento recebido ainda.'))""",
    """            body: entries.isEmpty && store.received <= 0
                ? Center(
                    child: _emptyState(Icons.payments_outlined,
                        'Nenhum pagamento ainda',
                        'Quando um cliente pagar, o pagamento aparece aqui.'))""",
    "estado vazio de pagamentos",
)
_rep170(
    """                    Text('Total já recebido: ${money.format(store.received)}',
                        style: const TextStyle(
                            fontSize: 20, fontWeight: FontWeight.bold)),""",
    """                    Container(
                      width: double.infinity,
                      padding: const EdgeInsets.all(18),
                      decoration: BoxDecoration(
                        color: _brandLight,
                        borderRadius: BorderRadius.circular(20),
                        border: Border.all(color: const Color(0xFFB9D8C2)),
                      ),
                      child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            const Text('TOTAL JÁ RECEBIDO',
                                style: TextStyle(
                                    color: _brandDark,
                                    fontSize: 12,
                                    letterSpacing: 1.2,
                                    fontWeight: FontWeight.w800)),
                            const SizedBox(height: 4),
                            Text(money.format(store.received),
                                style: const TextStyle(
                                    fontSize: 28,
                                    fontWeight: FontWeight.w800,
                                    color: _brandDark)),
                          ]),
                    ),""",
    "total já recebido em caixa",
)

# Diálogos: campos no padrão do tema (borda arredondada e foco verde).
_rep170(
    """        decoration: const InputDecoration(
          border: OutlineInputBorder(),
          helperText: 'Toque para escolher quem comprou fiado'),""",
    """        decoration: const InputDecoration(
          helperText: 'Toque para escolher quem comprou fiado'),""",
    "campo cliente do novo fiado",
)
_rep_all170(
    """                  border: OutlineInputBorder(
                      borderRadius: BorderRadius.circular(12)),
""",
    "",
    "campos de quem está cobrando",
)
_rep170(
    "labelText: 'Valor pago (R\\$)', border: OutlineInputBorder()),",
    "labelText: 'Valor pago (R\\$)', prefixText: 'R\\$ '),",
    "campo valor pago",
)

# Novo fiado: total calculado em caixa verde bem visível.
_rep170(
    """      const SizedBox(height: 8),
      Text(total == null
          ? 'Total da compra: informe a quantidade e o valor de cada um.'
          : 'Total da compra: '
              '${_fmtQuantity(_parseMoneyInput(quantity.text)!)} x '
              '${money.format(_parseMoneyInput(unitPrice.text)!)} = '
              '${money.format(total)}',
        style: const TextStyle(fontSize: 16, fontWeight: FontWeight.bold)),""",
    """      const SizedBox(height: 12),
      Container(
        width: double.infinity,
        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
        decoration: BoxDecoration(
          color: _brandLight,
          borderRadius: BorderRadius.circular(14),
          border: Border.all(color: const Color(0xFFB9D8C2)),
        ),
        child: Row(children: [
          const Icon(Icons.receipt_long_outlined, color: _brandDark),
          const SizedBox(width: 10),
          Expanded(
            child: Text(
                total == null
                    ? 'Total da compra: informe a quantidade e o valor de cada um.'
                    : 'Total da compra: '
                        '${_fmtQuantity(_parseMoneyInput(quantity.text)!)} x '
                        '${money.format(_parseMoneyInput(unitPrice.text)!)} = '
                        '${money.format(total)}',
                style: const TextStyle(
                    fontSize: 16,
                    fontWeight: FontWeight.w800,
                    color: _brandDark)),
          ),
        ]),
      ),""",
    "total do novo fiado em caixa",
)

# Mensagens para enviar (relatório, cobrança, recibo) em caixa suave
# com borda, fácil de ler antes de enviar.
_rep170(
    "    content: SingleChildScrollView(child: SelectableText(text)),",
    """    content: SingleChildScrollView(
      child: Container(
        width: double.infinity,
        padding: const EdgeInsets.all(14),
        decoration: BoxDecoration(
          color: const Color(0xFFF2F7F2),
          borderRadius: BorderRadius.circular(16),
          border: Border.all(color: _line),
        ),
        child: SelectableText(text),
      ),
    ),""",
    "caixa da mensagem para enviar",
)
_rep170(
    "    content: SingleChildScrollView(child: SelectableText(receipt)),",
    """    content: SingleChildScrollView(
      child: Container(
        width: double.infinity,
        padding: const EdgeInsets.all(14),
        decoration: BoxDecoration(
          color: const Color(0xFFF2F7F2),
          borderRadius: BorderRadius.circular(16),
          border: Border.all(color: _line),
        ),
        child: SelectableText(receipt),
      ),
    ),""",
    "caixa do recibo",
)

# Compra registrada: título com confirmação visual e mensagem em
# caixa verde com borda.
_rep170(
    """    builder: (dialogContext) => AlertDialog(
      title: const Text('Compra registrada'),""",
    """    builder: (dialogContext) => AlertDialog(
      title: Row(children: [
        _softIconCircle(Icons.check_circle_outline, _brandGreen, radius: 20),
        const SizedBox(width: 10),
        const Expanded(child: Text('Compra registrada')),
      ]),""",
    "título da compra registrada",
)
_rep170(
    """            Container(
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(
                color: const Color(0xFFE6F5EA),
                borderRadius: BorderRadius.circular(12),
              ),
              child: SelectableText(text),
            ),""",
    """            Container(
              width: double.infinity,
              padding: const EdgeInsets.all(14),
              decoration: BoxDecoration(
                color: const Color(0xFFE6F5EA),
                borderRadius: BorderRadius.circular(16),
                border: Border.all(color: const Color(0xFFB9D8C2)),
              ),
              child: SelectableText(text),
            ),""",
    "caixa da mensagem da compra",
)

# Pagamento: saldo atual e saldo que vai ficar em caixas claras.
_rep170(
    """                Align(alignment: Alignment.centerLeft, child: Text(
                    'Saldo atual: ${money.format(balance)}',
                    style: const TextStyle(fontWeight: FontWeight.w600))),""",
    """                Container(
                  width: double.infinity,
                  padding:
                      const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
                  decoration: BoxDecoration(
                    color: const Color(0xFFF2F7F2),
                    borderRadius: BorderRadius.circular(14),
                    border: Border.all(color: _line),
                  ),
                  child: Text('Saldo atual: ${money.format(balance)}',
                      style: const TextStyle(
                          fontSize: 16,
                          fontWeight: FontWeight.w700,
                          color: _ink)),
                ),""",
    "saldo atual no pagamento",
)
_rep170(
    """                Align(alignment: Alignment.centerLeft, child: Text(
                    'Saldo que vai ficar: ${money.format(remaining < 0 ? 0 : remaining)}',
                    style: const TextStyle(fontSize: 16, fontWeight: FontWeight.bold))),""",
    """                Container(
                  width: double.infinity,
                  padding:
                      const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
                  decoration: BoxDecoration(
                    color: _brandLight,
                    borderRadius: BorderRadius.circular(14),
                    border: Border.all(color: const Color(0xFFB9D8C2)),
                  ),
                  child: Text(
                      'Saldo que vai ficar: ${money.format(remaining < 0 ? 0 : remaining)}',
                      style: const TextStyle(
                          fontSize: 16,
                          fontWeight: FontWeight.w800,
                          color: _brandDark)),
                ),""",
    "saldo que vai ficar no pagamento",
)

# Conferências finais e versão 1.7.0 sincronizada.
for _needle170 in ("_statusPill", "_initialAvatar", "_emptyState",
                   "_softIconCircle", "0xFF055C2B", "Saldo em aberto",
                   "Lançar venda", "Compra registrada",
                   "Mensagem da última compra"):
    if _needle170 not in s:
        raise SystemExit(f"Melhoria não localizada (1.7.0): {_needle170}")
if "'1.6.2'" not in s:
    raise SystemExit("Rótulo de versão não localizado (1.7.0).")
s = s.replace("'1.6.2'", "'1.7.0'")
_pubspec_170 = Path("pubspec.yaml")
_p170 = _pubspec_170.read_text()
if "version: 1.6.2+24" not in _p170:
    raise SystemExit("Versão do pubspec não localizada (1.7.0).")
_pubspec_170.write_text(_p170.replace("version: 1.6.2+24", "version: 1.7.0+25", 1))

# --- 1.7.1: fonte menor no app inteiro e card de cliente sem
# sobreposição. Relato dele com print da 1.7.0: "Ficou grande demais
# a fonte diminuir todo app"; no card, a pílula de status vazava por
# baixo do saldo (o texto da pílula recebia largura ilimitada dentro
# da linha e pintava além da coluna). Só apresentação: nenhum dado,
# formato ou fluxo muda; nenhuma ação some.
def _rep171(old, new, label):
    global s
    if old not in s:
        raise SystemExit(f"Trecho não localizado (1.7.1): {label}")
    s = s.replace(old, new, 1)


def _rep_all171(old, new, label):
    global s
    if old not in s:
        raise SystemExit(f"Trecho não localizado (1.7.1): {label}")
    s = s.replace(old, new)


# Tema compacto: escala tipográfica menor, botões e campos mais
# baixos, barra inferior menor — mesmo visual moderno da 1.7.0.
_rep171(
    """      textTheme: const TextTheme(
        titleLarge: TextStyle(
            fontSize: 22, fontWeight: FontWeight.w800, color: _ink),
        titleMedium: TextStyle(
            fontSize: 17, fontWeight: FontWeight.w700, color: _ink),
        bodyLarge: TextStyle(fontSize: 16, color: _ink, height: 1.35),
        bodyMedium: TextStyle(fontSize: 14.5, color: _ink, height: 1.35),
        bodySmall: TextStyle(fontSize: 12.5, color: _muted, height: 1.3),
        labelLarge: TextStyle(fontSize: 15, fontWeight: FontWeight.w700),
      ),""",
    """      textTheme: const TextTheme(
        titleLarge: TextStyle(
            fontSize: 19, fontWeight: FontWeight.w800, color: _ink),
        titleMedium: TextStyle(
            fontSize: 15.5, fontWeight: FontWeight.w700, color: _ink),
        bodyLarge: TextStyle(fontSize: 14.5, color: _ink, height: 1.35),
        bodyMedium: TextStyle(fontSize: 13.5, color: _ink, height: 1.35),
        bodySmall: TextStyle(fontSize: 11.5, color: _muted, height: 1.3),
        labelLarge: TextStyle(fontSize: 14, fontWeight: FontWeight.w700),
      ),""",
    "escala tipográfica do tema",
)
_rep171(
    """        titleTextStyle: TextStyle(
            fontSize: 23,
            fontWeight: FontWeight.w800,
            color: _ink,
            letterSpacing: -0.5),
        iconTheme: IconThemeData(color: _brandDark, size: 26),
        actionsIconTheme: IconThemeData(color: _brandDark, size: 24),""",
    """        titleTextStyle: TextStyle(
            fontSize: 20,
            fontWeight: FontWeight.w800,
            color: _ink,
            letterSpacing: -0.5),
        iconTheme: IconThemeData(color: _brandDark, size: 23),
        actionsIconTheme: IconThemeData(color: _brandDark, size: 22),
        toolbarHeight: 56,""",
    "barra superior menor",
)
_rep171(
    "        margin: const EdgeInsets.only(bottom: 12),",
    "        margin: const EdgeInsets.only(bottom: 10),",
    "espaço entre cards",
)
_rep171(
    """        contentPadding:
            const EdgeInsets.symmetric(horizontal: 16, vertical: 16),""",
    """        contentPadding:
            const EdgeInsets.symmetric(horizontal: 14, vertical: 12),""",
    "campos mais baixos",
)
_rep171(
    """          minimumSize: const Size(0, 52),
          padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 14),
          textStyle: const TextStyle(fontSize: 16, fontWeight: FontWeight.w700),""",
    """          minimumSize: const Size(0, 46),
          padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 11),
          textStyle: const TextStyle(fontSize: 14.5, fontWeight: FontWeight.w700),""",
    "botão principal menor",
)
_rep171(
    """          minimumSize: const Size(0, 52),
          padding: const EdgeInsets.symmetric(horizontal: 18, vertical: 14),
          textStyle: const TextStyle(fontSize: 15, fontWeight: FontWeight.w600),""",
    """          minimumSize: const Size(0, 46),
          padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 11),
          textStyle: const TextStyle(fontSize: 14, fontWeight: FontWeight.w600),""",
    "botão secundário menor",
)
_rep171(
    """          minimumSize: const Size(0, 48),
          padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
          textStyle: const TextStyle(fontSize: 15, fontWeight: FontWeight.w600),""",
    """          minimumSize: const Size(0, 42),
          padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
          textStyle: const TextStyle(fontSize: 14, fontWeight: FontWeight.w600),""",
    "botão de texto menor",
)
_rep171(
    """        labelStyle: const TextStyle(fontWeight: FontWeight.w600, color: _ink),
        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),""",
    """        labelStyle: const TextStyle(
            fontSize: 13, fontWeight: FontWeight.w600, color: _ink),
        padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 5),""",
    "filtros menores",
)
_rep171("        height: 74,", "        height: 66,", "barra inferior mais baixa")
_rep171(
    """          (states) => IconThemeData(
            size: 26,""",
    """          (states) => IconThemeData(
            size: 23,""",
    "ícones da barra inferior",
)
_rep171(
    """          (states) => TextStyle(
            fontSize: 13,""",
    """          (states) => TextStyle(
            fontSize: 12,""",
    "rótulos da barra inferior",
)
_rep171(
    """        titleTextStyle: const TextStyle(
            fontSize: 20, fontWeight: FontWeight.w800, color: _ink),
        contentTextStyle:
            const TextStyle(fontSize: 15, color: _ink, height: 1.4),""",
    """        titleTextStyle: const TextStyle(
            fontSize: 17.5, fontWeight: FontWeight.w800, color: _ink),
        contentTextStyle:
            const TextStyle(fontSize: 14, color: _ink, height: 1.4),""",
    "diálogos menores",
)
_rep171(
    """        contentTextStyle: const TextStyle(
            color: Colors.white, fontSize: 15, fontWeight: FontWeight.w600),""",
    """        contentTextStyle: const TextStyle(
            color: Colors.white, fontSize: 13.5, fontWeight: FontWeight.w600),""",
    "aviso menor",
)
_rep171(
    """        contentPadding: EdgeInsets.symmetric(horizontal: 16, vertical: 8),
        titleTextStyle:
            TextStyle(fontSize: 16, fontWeight: FontWeight.w600, color: _ink),
        subtitleTextStyle: TextStyle(fontSize: 13.5, color: _muted),""",
    """        contentPadding: EdgeInsets.symmetric(horizontal: 14, vertical: 4),
        titleTextStyle:
            TextStyle(fontSize: 14.5, fontWeight: FontWeight.w600, color: _ink),
        subtitleTextStyle: TextStyle(fontSize: 12.5, color: _muted),""",
    "linhas de lista menores",
)
_rep171(
    """          minimumSize: const Size(0, 50),
          textStyle: const TextStyle(fontSize: 15, fontWeight: FontWeight.w700),""",
    """          minimumSize: const Size(0, 44),
          textStyle: const TextStyle(fontSize: 13.5, fontWeight: FontWeight.w700),""",
    "seletor de período menor",
)
_rep171(
    """        extendedTextStyle:
            TextStyle(fontSize: 16, fontWeight: FontWeight.w700),
        extendedPadding: EdgeInsets.symmetric(horizontal: 22, vertical: 16),""",
    """        extendedTextStyle:
            TextStyle(fontSize: 14.5, fontWeight: FontWeight.w700),
        extendedPadding: EdgeInsets.symmetric(horizontal: 18, vertical: 12),""",
    "botão flutuante menor",
)
# Componentes compartilhados menores. A pílula de status ganha texto
# flexível: ela encolhe e trunca com reticências dentro do espaço
# disponível, em vez de vazar por baixo do valor à direita.
_rep171(
    """    Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),""",
    """    Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),""",
    "pílula de status mais compacta",
)
_rep171(
    """        Container(
          width: 8,
          height: 8,
          decoration: BoxDecoration(
              color: onDark ? Colors.white : color, shape: BoxShape.circle),
        ),
        const SizedBox(width: 6),
        ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 230),
          child: Text(label,
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
              style: TextStyle(
                  fontSize: 12.5,
                  fontWeight: FontWeight.w700,
                  color: onDark ? Colors.white : color)),
        ),""",
    """        Container(
          width: 7,
          height: 7,
          decoration: BoxDecoration(
              color: onDark ? Colors.white : color, shape: BoxShape.circle),
        ),
        const SizedBox(width: 5),
        Flexible(
          child: Text(label,
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
              style: TextStyle(
                  fontSize: 11.5,
                  fontWeight: FontWeight.w700,
                  color: onDark ? Colors.white : color)),
        ),""",
    "texto da pílula flexível, sem vazar",
)
_rep171(
    "Widget _initialAvatar(String name, Color color, {double radius = 25}) {",
    "Widget _initialAvatar(String name, Color color, {double radius = 21}) {",
    "avatar do cliente menor",
)
_rep171(
    "Widget _softIconCircle(IconData icon, Color color, {double radius = 24}) =>",
    "Widget _softIconCircle(IconData icon, Color color, {double radius = 21}) =>",
    "ícone em círculo menor",
)
_rep171(
    """Widget _emptyState(IconData icon, String title, String subtitle) => Padding(
      padding: const EdgeInsets.symmetric(horizontal: 32, vertical: 36),
      child: Column(mainAxisSize: MainAxisSize.min, children: [
        _softIconCircle(icon, _brandGreen, radius: 34),
        const SizedBox(height: 16),
        Text(title,
            textAlign: TextAlign.center,
            style: const TextStyle(
                fontSize: 18, fontWeight: FontWeight.w800, color: _ink)),
        const SizedBox(height: 6),
        Text(subtitle,
            textAlign: TextAlign.center,
            style: const TextStyle(fontSize: 14, color: _muted, height: 1.35)),""",
    """Widget _emptyState(IconData icon, String title, String subtitle) => Padding(
      padding: const EdgeInsets.symmetric(horizontal: 28, vertical: 26),
      child: Column(mainAxisSize: MainAxisSize.min, children: [
        _softIconCircle(icon, _brandGreen, radius: 28),
        const SizedBox(height: 12),
        Text(title,
            textAlign: TextAlign.center,
            style: const TextStyle(
                fontSize: 16, fontWeight: FontWeight.w800, color: _ink)),
        const SizedBox(height: 5),
        Text(subtitle,
            textAlign: TextAlign.center,
            style: const TextStyle(fontSize: 13, color: _muted, height: 1.35)),""",
    "estado vazio menor",
)
# Globo e informações da barra superior acompanham a redução.
_rep_all171("                radius: 19,", "                radius: 17,", "círculos da barra superior")
_rep_all171(
    "child: Icon(Icons.language, size: 21, color: _brandDark),",
    "child: Icon(Icons.language, size: 19, color: _brandDark),",
    "globo menor",
)
_rep_all171(
    "child: Icon(Icons.info_outline, size: 21, color: _muted),",
    "child: Icon(Icons.info_outline, size: 19, color: _muted),",
    "informações menor",
)

# Início: dashboard mais compacto, valores principais menores e
# grade de indicadores proporcional.
_rep171(
    """    return ListView(padding: const EdgeInsets.all(16), children: [
      Container(padding: const EdgeInsets.all(20), decoration: BoxDecoration(""",
    """    return ListView(padding: const EdgeInsets.all(14), children: [
      Container(padding: const EdgeInsets.all(16), decoration: BoxDecoration(""",
    "respiro do dashboard",
)
_rep_all171(
    "style: const TextStyle(color: Colors.white, fontSize: 34,",
    "style: const TextStyle(color: Colors.white, fontSize: 28,",
    "valores principais do dashboard",
)
_rep171(
    """          const Padding(
            padding: EdgeInsets.symmetric(vertical: 14),""",
    """          const Padding(
            padding: EdgeInsets.symmetric(vertical: 10),""",
    "divisor do dashboard",
)
_rep171(
    """          child: Padding(
            padding: const EdgeInsets.all(14),""",
    """          child: Padding(
            padding: const EdgeInsets.all(11),""",
    "indicadores mais compactos",
)
_rep171(
    """                    CircleAvatar(
                      radius: 17,
                      backgroundColor: accent,
                      child: Icon(icon, color: Colors.white, size: 19),
                    ),""",
    """                    CircleAvatar(
                      radius: 15,
                      backgroundColor: accent,
                      child: Icon(icon, color: Colors.white, size: 17),
                    ),""",
    "ícone dos indicadores",
)
_rep171(
    """                  const SizedBox(height: 10),
                  Text(value,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: const TextStyle(
                          color: Colors.white,
                          fontSize: 18,
                          fontWeight: FontWeight.w800)),
                  const SizedBox(height: 2),
                  Text(label,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: const TextStyle(
                          color: Colors.white70, fontSize: 12.5)),""",
    """                  const SizedBox(height: 8),
                  Text(value,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: const TextStyle(
                          color: Colors.white,
                          fontSize: 16,
                          fontWeight: FontWeight.w800)),
                  const SizedBox(height: 2),
                  Text(label,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: const TextStyle(
                          color: Colors.white70, fontSize: 11.5)),""",
    "texto dos indicadores",
)
_rep171(
    "const Text('Acesso rápido', style: TextStyle(fontSize: 20, fontWeight: FontWeight.w800, color: _ink)),",
    "const Text('Acesso rápido', style: TextStyle(fontSize: 17, fontWeight: FontWeight.w800, color: _ink)),",
    "título Acesso rápido",
)
_rep171(
    """      contentPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 10),
      leading: _softIconCircle(icon, _brandGreen),
      title: Text(title,
          style: const TextStyle(
              fontSize: 16.5, fontWeight: FontWeight.w700, color: _ink)),""",
    """      contentPadding: const EdgeInsets.symmetric(horizontal: 14, vertical: 6),
      leading: _softIconCircle(icon, _brandGreen),
      title: Text(title,
          style: const TextStyle(
              fontSize: 15, fontWeight: FontWeight.w700, color: _ink)),""",
    "atalhos da Início menores",
)
_rep171(
    """                                    fontSize: 28,
                                    fontWeight: FontWeight.w800,
                                    color: _brandDark)),""",
    """                                    fontSize: 24,
                                    fontWeight: FontWeight.w800,
                                    color: _brandDark)),""",
    "total já recebido menor",
)
# Clientes: busca, ordenação, botões do topo e filtros compactos.
_rep171(
    """      Padding(
          padding: const EdgeInsets.fromLTRB(16, 16, 16, 8),""",
    """      Padding(
          padding: const EdgeInsets.fromLTRB(14, 12, 14, 6),""",
    "busca de clientes compacta",
)
_rep171(
    """            Container(
              height: 56,
              padding: const EdgeInsets.symmetric(horizontal: 12),""",
    """            Container(
              height: 48,
              padding: const EdgeInsets.symmetric(horizontal: 10),""",
    "ordenação mais baixa",
)
_rep171(
    """                style: const TextStyle(
                    fontSize: 15,
                    fontWeight: FontWeight.w600,
                    color: _ink),""",
    """                style: const TextStyle(
                    fontSize: 14,
                    fontWeight: FontWeight.w600,
                    color: _ink),""",
    "texto da ordenação",
)
_rep171(
    """      Padding(
          padding: const EdgeInsets.fromLTRB(16, 4, 16, 8),""",
    """      Padding(
          padding: const EdgeInsets.fromLTRB(14, 2, 14, 6),""",
    "botões do topo compactos",
)
_rep171(
    "padding: const EdgeInsets.fromLTRB(16, 2, 16, 8),",
    "padding: const EdgeInsets.fromLTRB(14, 0, 14, 6),",
    "filtros compactos",
)
_rep171(
    "padding: const EdgeInsets.fromLTRB(16, 4, 16, 16),",
    "padding: const EdgeInsets.fromLTRB(14, 2, 14, 14),",
    "lista de clientes compacta",
)

# Ações do card menores, mas ainda fáceis de tocar (ícone + rótulo
# numa caixa de cerca de 52 de altura total por ação).
_rep171(
    """    child: Padding(
      padding: const EdgeInsets.symmetric(horizontal: 3, vertical: 10),""",
    """    child: Padding(
      padding: const EdgeInsets.symmetric(horizontal: 3, vertical: 7),""",
    "respiro das ações do card",
)
_rep171(
    """          child: Padding(
            padding: const EdgeInsets.symmetric(vertical: 9, horizontal: 2),
            child: Column(mainAxisSize: MainAxisSize.min, children: [
              Icon(icon, size: 22, color: enabled ? c : Colors.black26),
              const SizedBox(height: 4),
              Text(label,
                  maxLines: 1,
                  softWrap: false,
                  style: TextStyle(
                      fontSize: 12,""",
    """          child: Padding(
            padding: const EdgeInsets.symmetric(vertical: 7, horizontal: 2),
            child: Column(mainAxisSize: MainAxisSize.min, children: [
              Icon(icon, size: 20, color: enabled ? c : Colors.black26),
              const SizedBox(height: 3),
              Text(label,
                  maxLines: 1,
                  softWrap: false,
                  style: TextStyle(
                      fontSize: 11.5,""",
    "ações do card menores",
)

# Card de cliente reorganizado: nome e saldo na primeira linha
# (saldo em coluna própria, com largura garantida e sem encolher),
# pílula de status em linha própria abaixo, ocupando só o espaço
# livre e truncando se precisar. Status e saldo nunca se cobrem,
# com nome longo ou saldo grande (ex.: R$ 1.234,56).
_rep171(
    """                            child: Padding(
                              padding:
                                  const EdgeInsets.fromLTRB(16, 16, 16, 10),
                              child: Row(children: [
                                _initialAvatar(c.name, color),
                                const SizedBox(width: 12),
                                Expanded(
                                    child: Column(
                                        crossAxisAlignment:
                                            CrossAxisAlignment.start,
                                        children: [
                                      Text(c.name,
                                          maxLines: 1,
                                          overflow: TextOverflow.ellipsis,
                                          style: const TextStyle(
                                              fontSize: 18,
                                              fontWeight: FontWeight.w800,
                                              color: _ink)),
                                      const SizedBox(height: 6),
                                      Align(
                                        alignment: Alignment.centerLeft,
                                        child: _statusPill(statusLine, color),
                                      ),
                                    ])),
                                const SizedBox(width: 12),
                                Column(
                                    crossAxisAlignment: CrossAxisAlignment.end,
                                    children: [
                                      const Text('Saldo em aberto',
                                          style: TextStyle(
                                              color: _muted, fontSize: 11.5)),
                                      const SizedBox(height: 2),
                                      Text(money.format(balance),
                                          maxLines: 1,
                                          softWrap: false,
                                          style: TextStyle(
                                              fontSize: 19,
                                              fontWeight: FontWeight.w800,
                                              color: settled
                                                  ? _statusGrey
                                                  : color)),
                                    ]),
                              ]),
                            ),""",
    """                            child: Padding(
                              padding:
                                  const EdgeInsets.fromLTRB(14, 12, 14, 8),
                              child: Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                    Row(children: [
                                      _initialAvatar(c.name, color),
                                      const SizedBox(width: 10),
                                      Expanded(
                                        child: Text(c.name,
                                            maxLines: 1,
                                            overflow: TextOverflow.ellipsis,
                                            style: const TextStyle(
                                                fontSize: 16,
                                                fontWeight: FontWeight.w800,
                                                color: _ink)),
                                      ),
                                      const SizedBox(width: 10),
                                      Column(
                                          crossAxisAlignment:
                                              CrossAxisAlignment.end,
                                          children: [
                                            const Text('Saldo em aberto',
                                                maxLines: 1,
                                                softWrap: false,
                                                style: TextStyle(
                                                    color: _muted,
                                                    fontSize: 10.5)),
                                            Text(money.format(balance),
                                                maxLines: 1,
                                                softWrap: false,
                                                style: TextStyle(
                                                    fontSize: 17,
                                                    fontWeight: FontWeight.w800,
                                                    color: settled
                                                        ? _statusGrey
                                                        : color)),
                                          ]),
                                    ]),
                                    const SizedBox(height: 7),
                                    Row(children: [
                                      Flexible(
                                          child:
                                              _statusPill(statusLine, color)),
                                    ]),
                                  ]),
                            ),""",
    "card de cliente sem sobreposição",
)
# Pílula à prova de sobreposição em qualquer lugar: a largura do
# texto é limitada pelo espaço que o pai realmente oferece (card de
# cliente, cabeçalho do detalhe, card de compra); sem o limite do pai,
# vale o teto de 230. O texto trunca com reticências, nunca vaza.
_rep171(
    """Widget _statusPill(String label, Color color, {bool onDark = false}) =>
    Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
      decoration: BoxDecoration(
        color: onDark ? Colors.white.withOpacity(.20) : color.withOpacity(.12),
        borderRadius: BorderRadius.circular(999),
        border: Border.all(
            color: onDark ? Colors.white38 : color.withOpacity(.35)),
      ),
      child: Row(mainAxisSize: MainAxisSize.min, children: [
        Container(
          width: 7,
          height: 7,
          decoration: BoxDecoration(
              color: onDark ? Colors.white : color, shape: BoxShape.circle),
        ),
        const SizedBox(width: 5),
        Flexible(
          child: Text(label,
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
              style: TextStyle(
                  fontSize: 11.5,
                  fontWeight: FontWeight.w700,
                  color: onDark ? Colors.white : color)),
        ),
      ]),
    );""",
    """Widget _statusPill(String label, Color color, {bool onDark = false}) =>
    LayoutBuilder(builder: (context, constraints) {
      final maxTextWidth = constraints.hasBoundedWidth
          ? (constraints.maxWidth - 30).clamp(24.0, 230.0)
          : 230.0;
      return Container(
        padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
        decoration: BoxDecoration(
          color:
              onDark ? Colors.white.withOpacity(.20) : color.withOpacity(.12),
          borderRadius: BorderRadius.circular(999),
          border: Border.all(
              color: onDark ? Colors.white38 : color.withOpacity(.35)),
        ),
        child: Row(mainAxisSize: MainAxisSize.min, children: [
          Container(
            width: 7,
            height: 7,
            decoration: BoxDecoration(
                color: onDark ? Colors.white : color, shape: BoxShape.circle),
          ),
          const SizedBox(width: 5),
          ConstrainedBox(
            constraints: BoxConstraints(maxWidth: maxTextWidth),
            child: Text(label,
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: TextStyle(
                    fontSize: 11.5,
                    fontWeight: FontWeight.w700,
                    color: onDark ? Colors.white : color)),
          ),
        ]),
      );
    });""",
    "pílula limitada ao espaço disponível",
)

# Detalhe do cliente: cabeçalho e compras compactos; saldo e pílula
# em linhas que não se cobrem (saldo flexível truncando, pílula com
# largura própria limitada).
_rep171(
    """        body: ListView(padding: const EdgeInsets.all(16), children: [
          Container(
            padding: const EdgeInsets.all(18),""",
    """        body: ListView(padding: const EdgeInsets.all(14), children: [
          Container(
            padding: const EdgeInsets.all(15),""",
    "cabeçalho do detalhe compacto",
)
_rep171(
    """                    CircleAvatar(
                      radius: 26,""",
    """                    CircleAvatar(
                      radius: 22,""",
    "avatar do detalhe menor",
)
_rep171(
    """                          style: const TextStyle(
                              fontSize: 22,
                              fontWeight: FontWeight.w800,
                              color: Colors.white)),""",
    """                          style: const TextStyle(
                              fontSize: 18,
                              fontWeight: FontWeight.w800,
                              color: Colors.white)),""",
    "inicial do detalhe menor",
)
_rep171(
    """                                style: const TextStyle(
                                    fontSize: 19,
                                    fontWeight: FontWeight.w800,
                                    color: Colors.white)),""",
    """                                style: const TextStyle(
                                    fontSize: 17,
                                    fontWeight: FontWeight.w800,
                                    color: Colors.white)),""",
    "nome no detalhe menor",
)
_rep171(
    """                                    style: const TextStyle(
                                        color: Colors.white70,
                                        fontSize: 13.5)),""",
    """                                    style: const TextStyle(
                                        color: Colors.white70,
                                        fontSize: 12.5)),""",
    "WhatsApp no detalhe menor",
)
_rep171(
    """                  const SizedBox(height: 16),
                  const Text('SALDO EM ABERTO',""",
    """                  const SizedBox(height: 12),
                  const Text('SALDO EM ABERTO',""",
    "respiro do saldo no detalhe",
)
_rep171(
    """                          style: const TextStyle(
                              fontSize: 32,
                              fontWeight: FontWeight.w800,
                              color: Colors.white)),""",
    """                          style: const TextStyle(
                              fontSize: 27,
                              fontWeight: FontWeight.w800,
                              color: Colors.white)),""",
    "saldo no detalhe menor",
)
_rep171(
    "const Text('Compras e pagamentos', style: TextStyle(fontSize: 19, fontWeight: FontWeight.w800, color: _ink)),",
    "const Text('Compras e pagamentos', style: TextStyle(fontSize: 17, fontWeight: FontWeight.w800, color: _ink)),",
    "título compras e pagamentos menor",
)
_rep171(
    """            return Card(color: Colors.white, child: Padding(
              padding: const EdgeInsets.fromLTRB(16, 14, 16, 8),""",
    """            return Card(color: Colors.white, child: Padding(
              padding: const EdgeInsets.fromLTRB(14, 11, 14, 6),""",
    "card de compra compacto",
)
_rep171(
    """                      style: const TextStyle(
                          fontSize: 16,
                          fontWeight: FontWeight.w700,
                          color: _ink))),""",
    """                      style: const TextStyle(
                          fontSize: 14.5,
                          fontWeight: FontWeight.w700,
                          color: _ink))),""",
    "descrição da compra menor",
)
_rep171(
    """                      style: const TextStyle(
                          fontSize: 16,
                          fontWeight: FontWeight.w800,
                          color: _ink)),""",
    """                      style: const TextStyle(
                          fontSize: 14.5,
                          fontWeight: FontWeight.w800,
                          color: _ink)),""",
    "valor da compra menor",
)
_rep171(
    """                        style: const TextStyle(
                            color: _muted,
                            fontSize: 13,
                            fontWeight: FontWeight.w600)),""",
    """                        style: const TextStyle(
                            color: _muted,
                            fontSize: 12,
                            fontWeight: FontWeight.w600)),""",
    "vencimento da compra menor",
)
# Gestão e precificação compactas.
_rep171(
    """  Widget _sectionTitle(String title) => Padding(
        padding: const EdgeInsets.only(top: 26, bottom: 12),
        child: Row(children: [
          Container(
            width: 5,
            height: 24,""",
    """  Widget _sectionTitle(String title) => Padding(
        padding: const EdgeInsets.only(top: 20, bottom: 9),
        child: Row(children: [
          Container(
            width: 5,
            height: 20,""",
    "títulos de seção compactos",
)
_rep_all171(
    """                    fontSize: 20,
                    fontWeight: FontWeight.w800,
                    color: _ink)),""",
    """                    fontSize: 17,
                    fontWeight: FontWeight.w800,
                    color: _ink)),""",
    "títulos da Gestão menores",
)
_rep171(
    """        Container(
          padding: const EdgeInsets.all(20),
          decoration: BoxDecoration(
              color: const Color(0xFFE5F5E9),""",
    """        Container(
          padding: const EdgeInsets.all(16),
          decoration: BoxDecoration(
              color: const Color(0xFFE5F5E9),""",
    "resultado da precificação compacto",
)
_rep171(
    """                style: const TextStyle(
                    fontSize: 36,
                    fontWeight: FontWeight.w800,
                    color: Color(0xFF176B37))),""",
    """                style: const TextStyle(
                    fontSize: 30,
                    fontWeight: FontWeight.w800,
                    color: Color(0xFF176B37))),""",
    "preço sugerido menor",
)

# Vendas compactas: cabeçalho, total do período e linhas.
_rep171(
    """            Container(
              padding: const EdgeInsets.all(20),
              decoration: BoxDecoration(
                gradient: const LinearGradient(
                    begin: Alignment.topLeft, end: Alignment.bottomRight, colors: [Color(0xFF055C2B), Color(0xFF0E9F4E)]),""",
    """            Container(
              padding: const EdgeInsets.all(16),
              decoration: BoxDecoration(
                gradient: const LinearGradient(
                    begin: Alignment.topLeft, end: Alignment.bottomRight, colors: [Color(0xFF055C2B), Color(0xFF0E9F4E)]),""",
    "cabeçalho de Vendas compacto",
)
_rep171(
    """                        style: const TextStyle(
                            color: Colors.white,
                            fontSize: 36,
                            fontWeight: FontWeight.w800)),""",
    """                        style: const TextStyle(
                            color: Colors.white,
                            fontSize: 29,
                            fontWeight: FontWeight.w800)),""",
    "vendas de hoje menor",
)
_rep171(
    """                    style: const TextStyle(
                        fontSize: 16, fontWeight: FontWeight.bold)),""",
    """                    style: const TextStyle(
                        fontSize: 14.5, fontWeight: FontWeight.bold)),""",
    "rótulo do período menor",
)
_rep171(
    """                    child: Text('Total do período',
                        style: TextStyle(fontSize: 16)),""",
    """                    child: Text('Total do período',
                        style: TextStyle(fontSize: 14.5)),""",
    "rótulo total do período",
)
_rep171(
    """                      style: const TextStyle(
                          fontSize: 21,
                          fontWeight: FontWeight.w800,
                          color: _brandDark)),""",
    """                      style: const TextStyle(
                          fontSize: 18,
                          fontWeight: FontWeight.w800,
                          color: _brandDark)),""",
    "total do período menor",
)
_rep171(
    """                                    style: TextStyle(fontSize: 16)),
                              ),
                              const SizedBox(width: 12),
                              Text(money.format(sale.amount),
                                  maxLines: 1,
                                  softWrap: false,
                                  style: const TextStyle(
                                      fontSize: 16,
                                      fontWeight: FontWeight.w600)),""",
    """                                    style: TextStyle(fontSize: 14.5)),
                              ),
                              const SizedBox(width: 12),
                              Text(money.format(sale.amount),
                                  maxLines: 1,
                                  softWrap: false,
                                  style: const TextStyle(
                                      fontSize: 14.5,
                                      fontWeight: FontWeight.w600)),""",
    "linha de venda menor",
)
_rep171(
    "                                  radius: 19),",
    "                                  radius: 17),",
    "ícone da venda menor",
)

# Diálogos: total do fiado, saldos do pagamento e botão de enviar
# acompanham a redução (a conta continua bem visível).
_rep171(
    """                style: const TextStyle(
                    fontSize: 16,
                    fontWeight: FontWeight.w800,
                    color: _brandDark)),""",
    """                style: const TextStyle(
                    fontSize: 14.5,
                    fontWeight: FontWeight.w800,
                    color: _brandDark)),""",
    "total do novo fiado menor",
)
_rep171(
    """                      style: const TextStyle(
                          fontSize: 16,
                          fontWeight: FontWeight.w700,
                          color: _ink)),""",
    """                      style: const TextStyle(
                          fontSize: 14.5,
                          fontWeight: FontWeight.w700,
                          color: _ink)),""",
    "saldo atual menor",
)
_rep171(
    """                      style: const TextStyle(
                          fontSize: 16,
                          fontWeight: FontWeight.w800,
                          color: _brandDark)),""",
    """                      style: const TextStyle(
                          fontSize: 14.5,
                          fontWeight: FontWeight.w800,
                          color: _brandDark)),""",
    "saldo que vai ficar menor",
)
_rep171(
    """                  minimumSize: const Size.fromHeight(52),""",
    """                  minimumSize: const Size.fromHeight(48),""",
    "botão enviar no WhatsApp menor",
)
_rep171(
    """                label: const Text('Enviar no WhatsApp',
                    style: TextStyle(fontSize: 16)),""",
    """                label: const Text('Enviar no WhatsApp',
                    style: TextStyle(fontSize: 14.5)),""",
    "texto enviar no WhatsApp menor",
)

_rep171(
    """                child: Text('Estabelecimento e Pix',
                    style: TextStyle(
                        fontSize: 20,
                        fontWeight: FontWeight.w800,
                        color: _ink)),""",
    """                child: Text('Estabelecimento e Pix',
                    style: TextStyle(
                        fontSize: 17,
                        fontWeight: FontWeight.w800,
                        color: _ink)),""",
    "título Estabelecimento e Pix menor",
)
_rep171(
    """        child: Padding(
          padding: const EdgeInsets.all(18),
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Row(children: [
              _softIconCircle(Icons.pix, _brandDark),""",
    """        child: Padding(
          padding: const EdgeInsets.all(15),
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Row(children: [
              _softIconCircle(Icons.pix, _brandDark),""",
    "card Estabelecimento e Pix compacto",
)

# Conferências finais e versão 1.7.1 sincronizada.
for _needle171 in ("LayoutBuilder", "maxTextWidth", "Saldo em aberto",
                   "Compra registrada", "Mensagem da última compra",
                   "Lançar venda"):
    if _needle171 not in s:
        raise SystemExit(f"Melhoria não localizada (1.7.1): {_needle171}")
if "maxWidth: 230" in s:
    raise SystemExit("Pílula antiga ainda presente (1.7.1).")
if "'1.7.0'" not in s:
    raise SystemExit("Rótulo de versão não localizado (1.7.1).")
s = s.replace("'1.7.0'", "'1.7.1'")
_pubspec_171 = Path("pubspec.yaml")
_p171 = _pubspec_171.read_text()
if "version: 1.7.0+25" not in _p171:
    raise SystemExit("Versão do pubspec não localizada (1.7.1).")
_pubspec_171.write_text(_p171.replace("version: 1.7.0+25", "version: 1.7.1+26", 1))


# --- 1.8.0: novo layout da Início no estilo da imagem que ele
# propôs ("Que tal assim layout?"): topo com lojinha, sino e avatar,
# card verde "Total em fiado" com lojinha desenhada, Resumo de hoje,
# Contas do fiado, Atalhos e aviso de backup. Adaptado ao app real:
# globo Site e ajuda e ⓘ continuam no topo, sino leva aos vencidos,
# avatar abre a Gestão, vendas de hoje separadas do fiado, todos os
# indicadores e acessos anteriores continuam alcançáveis e a escala
# de fonte da 1.7.1 é mantida. Sem mudança de dados/formato.
_dashboard180 = r'''
class DashboardPage extends StatelessWidget {
  const DashboardPage(
      {super.key,
      required this.store,
      required this.onNavigate,
      required this.onOpenCustomers});
  final AppStore store;
  final ValueChanged<int> onNavigate;
  final ValueChanged<String> onOpenCustomers;

  /// Relatório de vendas do mês atual, mesmo formato do relatório da
  /// aba Vendas, para o atalho Relatórios abrir direto da Início.
  String _monthReportText(DateTime today) {
    final monthSales = store.sales
        .where((v) => v.date.year == today.year && v.date.month == today.month)
        .toList()
      ..sort((a, b) => a.date.compareTo(b.date));
    final byDay = <DateTime, List<SaleRecord>>{};
    for (final sale in monthSales) {
      byDay.putIfAbsent(_dateOnly(sale.date), () => []).add(sale);
    }
    final month = _monthNames[today.month - 1];
    final buffer = StringBuffer()
      ..writeln(
          '*Relatório de vendas${store.shopName.trim().isEmpty ? '' : ' — ${store.shopName.trim()}'}*')
      ..writeln(
          'Período: ${month[0].toUpperCase()}${month.substring(1)} de ${today.year}')
      ..writeln('------------------------------');
    if (monthSales.isEmpty) {
      buffer.writeln('Nenhuma venda neste período.');
    }
    final days = byDay.keys.toList()..sort();
    for (final day in days) {
      final daySales = byDay[day]!;
      final dayTotal = daySales.fold(0.0, (sum, v) => sum + v.amount);
      buffer.writeln(
          '${dates.format(day)}: ${money.format(dayTotal)} (${daySales.length} venda(s))');
    }
    final total = monthSales.fold(0.0, (sum, v) => sum + v.amount);
    buffer
      ..writeln('------------------------------')
      ..writeln('*Total do período: ${money.format(total)}*');
    return buffer.toString().trim();
  }

  @override
  Widget build(BuildContext context) {
    final today = _dateOnly(DateTime.now());
    final open = store.debts.where((d) => d.balance > 0).toList();
    final openCustomers = open.map((d) => d.customerId).toSet().length;
    final aVencer = store.debts
        .where((d) => d.status == 'Em dia')
        .fold(0.0, (sum, d) => sum + d.balance);
    final salesToday = store.sales
        .where((v) => _dateOnly(v.date) == today)
        .fold(0.0, (sum, v) => sum + v.amount);
    final salesMonth = store.sales
        .where((v) => v.date.year == today.year && v.date.month == today.month)
        .fold(0.0, (sum, v) => sum + v.amount);
    final receivedToday = store.debts.fold(
        0.0,
        (sum, d) =>
            sum +
            d.payments
                .where((p) => _dateOnly(p.date) == today)
                .fold(0.0, (s, p) => s + p.amount));
    final needsBackup = store.lastBackupAt == null ||
        DateTime.now().difference(store.lastBackupAt!).inDays >= 7;
    return ListView(padding: const EdgeInsets.all(14), children: [
      // Card verde principal: total em fiado, com a lojinha desenhada
      // com ícones do próprio app à direita, sem cobrir o valor.
      Container(
        decoration: BoxDecoration(
          gradient: const LinearGradient(
              begin: Alignment.topLeft,
              end: Alignment.bottomRight,
              colors: [Color(0xFF055C2B), Color(0xFF0E9F4E)]),
          borderRadius: BorderRadius.circular(24),
          boxShadow: [
            BoxShadow(
                color: const Color(0xFF065F2E).withOpacity(.28),
                blurRadius: 18,
                offset: const Offset(0, 8))
          ],
        ),
        child: Material(
          color: Colors.transparent,
          borderRadius: BorderRadius.circular(24),
          child: InkWell(
            borderRadius: BorderRadius.circular(24),
            onTap: () => onOpenCustomers('todos'),
            child: Padding(
              padding: const EdgeInsets.fromLTRB(16, 16, 12, 16),
              child: Row(children: [
                Expanded(
                  child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        const Row(children: [
                          Icon(Icons.layers_outlined,
                              color: Colors.white70, size: 17),
                          SizedBox(width: 6),
                          Expanded(
                            child: Text('Total em fiado',
                                maxLines: 1,
                                overflow: TextOverflow.ellipsis,
                                style: TextStyle(
                                    color: Colors.white70, fontSize: 13.5)),
                          ),
                        ]),
                        const SizedBox(height: 6),
                        FittedBox(
                          fit: BoxFit.scaleDown,
                          alignment: Alignment.centerLeft,
                          child: Text(money.format(store.totalReceivable),
                              maxLines: 1,
                              style: const TextStyle(
                                  color: Colors.white,
                                  fontSize: 30,
                                  fontWeight: FontWeight.w800)),
                        ),
                        const SizedBox(height: 6),
                        Text(
                            open.isEmpty
                                ? 'Nenhum fiado em aberto'
                                : '${open.length} ${open.length == 1 ? 'lançamento' : 'lançamentos'} em aberto • '
                                    '$openCustomers ${openCustomers == 1 ? 'cliente devendo' : 'clientes devendo'}',
                            style: const TextStyle(
                                color: Colors.white, fontSize: 12.5)),
                      ]),
                ),
                const SizedBox(width: 8),
                // Lojinha discreta: toldo e fachada com formas simples.
                SizedBox(
                  width: 72,
                  child: Column(mainAxisSize: MainAxisSize.min, children: [
                    Container(
                      width: 68,
                      height: 20,
                      decoration: const BoxDecoration(
                        color: Color(0xFF35C26E),
                        borderRadius: BorderRadius.vertical(
                            top: Radius.circular(10),
                            bottom: Radius.circular(8)),
                      ),
                    ),
                    Container(
                      width: 56,
                      height: 42,
                      decoration: BoxDecoration(
                        color: Colors.white.withOpacity(.16),
                        borderRadius: const BorderRadius.vertical(
                            bottom: Radius.circular(8)),
                      ),
                      child: const Icon(Icons.storefront_outlined,
                          color: Colors.white70, size: 28),
                    ),
                  ]),
                ),
              ]),
            ),
          ),
        ),
      ),
      const SizedBox(height: 18),
      const Text('Resumo de hoje',
          style: TextStyle(
              fontSize: 17, fontWeight: FontWeight.w800, color: _ink)),
      const SizedBox(height: 10),
      Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Expanded(
            child: _summaryCard(
                Icons.attach_money, _brandGreen, 'Vendas',
                money.format(salesToday), () => onNavigate(1))),
        const SizedBox(width: 10),
        Expanded(
            child: _summaryCard(
                Icons.check_circle_outline,
                const Color(0xFF00897B),
                'Recebidos',
                money.format(receivedToday),
                () => Navigator.of(context).push(MaterialPageRoute(
                    builder: (_) => PaymentsPage(store: store))))),
        const SizedBox(width: 10),
        Expanded(
            child: _summaryCard(Icons.calendar_month_outlined,
                _statusOrange, 'Perto de vencer',
                money.format(store.nearDue),
                () => onOpenCustomers('perto'))),
      ]),
      const SizedBox(height: 18),
      const Text('Contas do fiado',
          style: TextStyle(
              fontSize: 17, fontWeight: FontWeight.w800, color: _ink)),
      const SizedBox(height: 10),
      Container(
        decoration: BoxDecoration(
          color: Colors.white,
          borderRadius: BorderRadius.circular(20),
          border: Border.all(color: _line),
        ),
        child: Column(children: [
          _accountRow(Icons.warning_amber_outlined, _statusRed, 'Vencidos',
              money.format(store.overdue), _statusRed,
              () => onOpenCustomers('atrasados')),
          const Divider(height: 1, indent: 62),
          _accountRow(Icons.event_available_outlined, _statusGreen,
              'A vencer', money.format(aVencer), _statusGreen,
              () => onOpenCustomers('emdia')),
          const Divider(height: 1, indent: 62),
          _accountRow(Icons.payments_outlined, const Color(0xFF00897B),
              'Já recebido', money.format(store.received),
              const Color(0xFF00897B),
              () => Navigator.of(context).push(MaterialPageRoute(
                  builder: (_) => PaymentsPage(store: store)))),
          const Divider(height: 1, indent: 62),
          _accountRow(Icons.people_outline, const Color(0xFF1565C0),
              'Clientes', store.customers.length.toString(),
              const Color(0xFF1565C0), () => onOpenCustomers('todos')),
          const Divider(height: 1, indent: 62),
          _accountRow(Icons.point_of_sale_outlined, const Color(0xFF6A1B9A),
              'Vendas do mês', money.format(salesMonth),
              const Color(0xFF6A1B9A), () => onNavigate(1)),
        ]),
      ),
      const SizedBox(height: 18),
      const Text('Atalhos',
          style: TextStyle(
              fontSize: 17, fontWeight: FontWeight.w800, color: _ink)),
      const SizedBox(height: 10),
      Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Expanded(
            child: _shortcutCard(Icons.add, _brandGreen, 'Nova venda',
                () => _addSale(context, store))),
        const SizedBox(width: 10),
        Expanded(
            child: _shortcutCard(Icons.people_outline,
                const Color(0xFF1565C0), 'Clientes',
                () => onOpenCustomers('todos'))),
        const SizedBox(width: 10),
        Expanded(
            child: _shortcutCard(Icons.bar_chart_outlined,
                const Color(0xFF6A1B9A), 'Relatórios',
                () => _shareTextDialog(context, 'Relatório de vendas',
                    _monthReportText(today)))),
        const SizedBox(width: 10),
        Expanded(
            child: _shortcutCard(Icons.settings_outlined, _muted,
                'Configurações', () => onNavigate(3))),
      ]),
      const SizedBox(height: 10),
      Row(children: [
        Expanded(
          child: FilledButton.icon(
            onPressed: () => _addDebt(context, store),
            icon: const Icon(Icons.add_card, size: 19),
            label: const Text('Novo fiado'),
          ),
        ),
        const SizedBox(width: 10),
        Expanded(
          child: OutlinedButton.icon(
            onPressed: () => _addCustomer(context, store),
            icon: const Icon(Icons.person_add_alt, size: 19),
            label: const Text('Novo cliente'),
          ),
        ),
      ]),
      const SizedBox(height: 14),
      if (needsBackup)
        Container(
          decoration: BoxDecoration(
            color: const Color(0xFFFFF3E0),
            borderRadius: BorderRadius.circular(20),
            border: Border.all(color: const Color(0xFFFFE0B2)),
          ),
          child: ListTile(
            contentPadding:
                const EdgeInsets.symmetric(horizontal: 14, vertical: 6),
            leading: _softIconCircle(
                Icons.cloud_upload_outlined, const Color(0xFFEF6C00)),
            title: Text(
                store.lastBackupAt == null
                    ? 'Você ainda não fez backup'
                    : 'Último backup em ${dates.format(store.lastBackupAt!)}',
                style: const TextStyle(
                    fontSize: 14.5,
                    fontWeight: FontWeight.w800,
                    color: _ink)),
            subtitle: const Text(
                'Faça backup para não perder seus dados se trocar ou perder o celular.',
                style: TextStyle(fontSize: 12.5)),
            trailing: const Icon(Icons.chevron_right),
            onTap: () => onNavigate(3),
          ),
        )
      else
        Container(
          decoration: BoxDecoration(
            color: _brandLight,
            borderRadius: BorderRadius.circular(20),
            border: Border.all(color: const Color(0xFFB9D8C2)),
          ),
          child: ListTile(
            contentPadding:
                const EdgeInsets.symmetric(horizontal: 14, vertical: 2),
            leading: _softIconCircle(
                Icons.cloud_done_outlined, _brandGreen, radius: 20),
            title: Text(
                'Backup feito em ${dates.format(store.lastBackupAt!)}',
                style: const TextStyle(
                    fontSize: 13.5,
                    fontWeight: FontWeight.w700,
                    color: _brandDark)),
            trailing: const Icon(Icons.chevron_right, size: 20),
            onTap: () => onNavigate(3),
          ),
        ),
    ]);
  }
}

/// Card branco do Resumo de hoje: ícone em círculo colorido, rótulo e
/// valor, clicável para a tela correspondente.
Widget _summaryCard(IconData icon, Color color, String label, String value,
        VoidCallback onTap) =>
    Container(
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(18),
        border: Border.all(color: _line),
      ),
      child: Material(
        color: Colors.transparent,
        borderRadius: BorderRadius.circular(18),
        child: InkWell(
          borderRadius: BorderRadius.circular(18),
          onTap: onTap,
          child: Padding(
            padding: const EdgeInsets.all(12),
            child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  _softIconCircle(icon, color, radius: 19),
                  const SizedBox(height: 8),
                  Text(label,
                      maxLines: 2,
                      style:
                          const TextStyle(fontSize: 12.5, color: _muted)),
                  const SizedBox(height: 2),
                  FittedBox(
                    fit: BoxFit.scaleDown,
                    alignment: Alignment.centerLeft,
                    child: Text(value,
                        maxLines: 1,
                        style: const TextStyle(
                            fontSize: 15.5,
                            fontWeight: FontWeight.w800,
                            color: _ink)),
                  ),
                ]),
          ),
        ),
      ),
    );

/// Linha clicável de Contas do fiado: ícone em círculo, nome, valor
/// colorido à direita e seta.
Widget _accountRow(IconData icon, Color color, String label, String value,
        Color valueColor, VoidCallback onTap) =>
    ListTile(
      contentPadding: const EdgeInsets.symmetric(horizontal: 14, vertical: 2),
      leading: _softIconCircle(icon, color, radius: 20),
      title: Text(label,
          maxLines: 1,
          overflow: TextOverflow.ellipsis,
          style: const TextStyle(
              fontSize: 14.5, fontWeight: FontWeight.w600, color: _ink)),
      trailing: Row(mainAxisSize: MainAxisSize.min, children: [
        ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 130),
          child: FittedBox(
            fit: BoxFit.scaleDown,
            child: Text(value,
                maxLines: 1,
                style: TextStyle(
                    fontSize: 15,
                    fontWeight: FontWeight.w800,
                    color: valueColor)),
          ),
        ),
        const SizedBox(width: 2),
        const Icon(Icons.chevron_right, size: 20, color: _muted),
      ]),
      onTap: onTap,
    );

/// Card branco de atalho: ícone em círculo colorido e nome embaixo.
Widget _shortcutCard(
        IconData icon, Color color, String label, VoidCallback onTap) =>
    Container(
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(18),
        border: Border.all(color: _line),
      ),
      child: Material(
        color: Colors.transparent,
        borderRadius: BorderRadius.circular(18),
        child: InkWell(
          borderRadius: BorderRadius.circular(18),
          onTap: onTap,
          child: Padding(
            padding: const EdgeInsets.symmetric(horizontal: 4, vertical: 12),
            child: Column(mainAxisSize: MainAxisSize.min, children: [
              _softIconCircle(icon, color, radius: 21),
              const SizedBox(height: 7),
              FittedBox(
                fit: BoxFit.scaleDown,
                child: Text(label,
                    maxLines: 1,
                    style: const TextStyle(
                        fontSize: 12.5,
                        fontWeight: FontWeight.w600,
                        color: _ink)),
              ),
            ]),
          ),
        ),
      ),
    );

'''
_start180 = s.find("class DashboardPage extends StatelessWidget {")
_end180 = s.find("/// Lista de pagamentos já recebidos")
if _start180 < 0 or _end180 < 0 or _end180 <= _start180:
    raise SystemExit("Bloco da Início não localizado (1.8.0).")
s = s[:_start180] + _dashboard180 + "\n" + s[_end180:]

_appbar180 = r'''
        appBar: AppBar(
          titleSpacing: 14,
          title: Row(mainAxisSize: MainAxisSize.min, children: [
            Container(
              width: 34,
              height: 34,
              decoration: BoxDecoration(
                color: _brandLight,
                borderRadius: BorderRadius.circular(10),
              ),
              child: const Icon(Icons.storefront,
                  size: 21, color: _brandGreen),
            ),
            const SizedBox(width: 9),
            const Flexible(
              child: Text('Fiado Livre',
                  maxLines: 1, overflow: TextOverflow.ellipsis),
            ),
          ]),
          actions: [
            // Sino: leva aos vencidos (ou perto de vencer), com
            // pontinho vermelho quando há fiado vencido.
            IconButton(
              tooltip: 'Vencidos e perto de vencer',
              visualDensity: VisualDensity.compact,
              onPressed: () => setState(() {
                customersFilter =
                    widget.store.overdue > 0 ? 'atrasados' : 'perto';
                index = 2;
              }),
              icon: Stack(clipBehavior: Clip.none, children: [
                const Icon(Icons.notifications_outlined,
                    size: 23, color: _ink),
                if (widget.store.overdue > 0)
                  Positioned(
                    right: -1,
                    top: -1,
                    child: Container(
                      width: 9,
                      height: 9,
                      decoration: BoxDecoration(
                        color: _statusRed,
                        shape: BoxShape.circle,
                        border: Border.all(
                            color: const Color(0xFFF2F7F2), width: 1.5),
                      ),
                    ),
                  ),
              ]),
            ),
            IconButton(
              tooltip: 'Site e ajuda',
              visualDensity: VisualDensity.compact,
              onPressed: () => _showSiteMenu(context),
              icon: const CircleAvatar(
                radius: 16,
                backgroundColor: _brandLight,
                child: Icon(Icons.language, size: 18, color: _brandDark),
              ),
            ),
            IconButton(
              tooltip: 'Sobre o app',
              visualDensity: VisualDensity.compact,
              onPressed: () => _showAbout(context),
              icon: const CircleAvatar(
                radius: 16,
                backgroundColor: Colors.white,
                child: Icon(Icons.info_outline, size: 18, color: _muted),
              ),
            ),
            // Avatar do estabelecimento: abre a Gestão.
            IconButton(
              tooltip: 'Meu estabelecimento',
              visualDensity: VisualDensity.compact,
              onPressed: () => setState(() => index = 3),
              icon: CircleAvatar(
                radius: 16,
                backgroundColor: _brandLight,
                child: widget.store.shopName.trim().isEmpty
                    ? const Icon(Icons.person_outline,
                        size: 19, color: _brandDark)
                    : Text(widget.store.shopName.trim()[0].toUpperCase(),
                        style: const TextStyle(
                            fontSize: 15,
                            fontWeight: FontWeight.w800,
                            color: _brandDark)),
              ),
            ),
            const SizedBox(width: 4),
          ],
        ),
'''
_appbar_pat180 = re.compile(
    r"        appBar: AppBar\(title: const Text\('Fiado Livre'.*?\n          \]\),\n",
    re.S)
if not _appbar_pat180.search(s):
    raise SystemExit("Barra superior não localizada (1.8.0).")
s = _appbar_pat180.sub(lambda _m: _appbar180, s, count=1)

for _needle180 in ("Total em fiado", "Resumo de hoje", "Contas do fiado",
                   "Atalhos", "Você ainda não fez backup",
                   "Vencidos e perto de vencer", "Meu estabelecimento",
                   "Site e ajuda", "Sobre o app", "Novo fiado",
                   "Novo cliente", "Compra registrada",
                   "Mensagem da última compra"):
    if _needle180 not in s:
        raise SystemExit(f"Melhoria não localizada (1.8.0): {_needle180}")
for _gone180 in ("VALOR EM FIADO", "VALOR DAS VENDAS DE HOJE",
                 "Acesso rápido", "_dashItem"):
    if _gone180 in s:
        raise SystemExit(f"Layout antigo ainda presente (1.8.0): {_gone180}")
if "'1.7.1'" not in s:
    raise SystemExit("Rótulo de versão não localizado (1.8.0).")
s = s.replace("'1.7.1'", "'1.8.0'")
_pubspec_180 = Path("pubspec.yaml")
_p180 = _pubspec_180.read_text()
if "version: 1.7.1+26" not in _p180:
    raise SystemExit("Versão do pubspec não localizada (1.8.0).")
_pubspec_180.write_text(_p180.replace("version: 1.7.1+26", "version: 1.8.0+27", 1))

main.write_text(s)
print("Versão 1.8.0: novo layout da Início (Total em fiado, Resumo "
      "de hoje, Contas do fiado, Atalhos e aviso de backup).")


# --- 1.9.0: cards da Início por forma de recebimento, sem repetir.
# Pedido dele com print da 1.8.0: verde Pix/Débito somando, laranja
# Fiado somando os fiados, vermelho Vencidos, azul Cartão de crédito,
# sem repetir valor em várias seções; clicar abre o relatório.
# Forma de pagamento vira campo opcional ('method') em venda e em
# pagamento de fiado: 'pix_debito', 'credito' ou 'dinheiro'. Venda ou
# pagamento antigo sem o campo continua válido, entra como "Sem forma
# registrada" no relatório e nunca é inventado dentro de Pix/Cartão.
# Dinheiro não tem card próprio: aparece no relatório por forma e no
# relatório de vendas, sem somar com categoria diferente.

def _rep190(old, new, label):
    global s
    if old not in s:
        raise SystemExit(f"Trecho não localizado (1.9.0): {label}")
    s = s.replace(old, new, 1)

# Modelos: campo opcional de forma de pagamento, compatível com
# dados e backups antigos (campo ausente = sem forma registrada).
_rep190(r'''class SaleRecord {
  SaleRecord({required this.id, required this.amount, required this.date});
  final String id;
  double amount;
  DateTime date;
  Map<String, dynamic> toJson() =>
      {'id': id, 'amount': amount, 'date': date.toIso8601String()};
  factory SaleRecord.fromJson(Map<String, dynamic> j) => SaleRecord(
    id: (j['id'] ?? '').toString(),
    amount: (j['amount'] as num?)?.toDouble() ?? 0,
    date: DateTime.tryParse((j['date'] ?? '').toString()) ?? DateTime.now());
}

class PaymentRecord {
  PaymentRecord({required this.amount, required this.date});
  final double amount;
  final DateTime date;
  Map<String, dynamic> toJson() => {'amount': amount, 'date': date.toIso8601String()};
  factory PaymentRecord.fromJson(Map<String, dynamic> j) => PaymentRecord(
    amount: (j['amount'] as num?)?.toDouble() ?? 0,
    date: DateTime.tryParse((j['date'] ?? '').toString()) ?? DateTime.now());
}
''', r'''class SaleRecord {
  SaleRecord(
      {required this.id, required this.amount, required this.date, this.method});
  final String id;
  double amount;
  DateTime date;

  /// Forma de recebimento: 'pix_debito', 'credito', 'dinheiro' ou
  /// null nas vendas antigas, de antes deste campo existir.
  String? method;
  Map<String, dynamic> toJson() => {
        'id': id,
        'amount': amount,
        'date': date.toIso8601String(),
        'method': method
      };
  factory SaleRecord.fromJson(Map<String, dynamic> j) => SaleRecord(
      id: (j['id'] ?? '').toString(),
      amount: (j['amount'] as num?)?.toDouble() ?? 0,
      date: DateTime.tryParse((j['date'] ?? '').toString()) ?? DateTime.now(),
      method: _validMethod(j['method']));
}

class PaymentRecord {
  PaymentRecord({required this.amount, required this.date, this.method});
  final double amount;
  final DateTime date;

  /// Forma de recebimento do pagamento, opcional como na venda.
  final String? method;
  Map<String, dynamic> toJson() =>
      {'amount': amount, 'date': date.toIso8601String(), 'method': method};
  factory PaymentRecord.fromJson(Map<String, dynamic> j) => PaymentRecord(
      amount: (j['amount'] as num?)?.toDouble() ?? 0,
      date: DateTime.tryParse((j['date'] ?? '').toString()) ?? DateTime.now(),
      method: _validMethod(j['method']));
}

/// Formas de recebimento que a pessoa pode escolher ao lançar uma
/// venda ou registrar um pagamento de fiado.
const List<({String code, String label, IconData icon, Color color})>
    _paymentMethods = [
  (
    code: 'pix_debito',
    label: 'Pix / Débito',
    icon: Icons.pix,
    color: Color(0xFF0B7A3E)
  ),
  (
    code: 'credito',
    label: 'Cartão de crédito',
    icon: Icons.credit_card_outlined,
    color: Color(0xFF1565C0)
  ),
  (
    code: 'dinheiro',
    label: 'Dinheiro',
    icon: Icons.payments_outlined,
    color: Color(0xFF00897B)
  ),
];

/// Só aceita código conhecido; qualquer outra coisa (inclusive campo
/// ausente em dado antigo) vira null = sem forma registrada.
String? _validMethod(Object? value) => switch (value) {
      'pix_debito' || 'credito' || 'dinheiro' => value as String,
      _ => null,
    };

String _methodLabel(String? code) => switch (code) {
      'pix_debito' => 'Pix / Débito',
      'credito' => 'Cartão de crédito',
      'dinheiro' => 'Dinheiro',
      _ => 'Sem forma registrada',
    };

Color _methodColor(String? code) => switch (code) {
      'pix_debito' => const Color(0xFF0B7A3E),
      'credito' => const Color(0xFF1565C0),
      'dinheiro' => const Color(0xFF00897B),
      _ => const Color(0xFF757575),
    };

IconData _methodIcon(String? code) => switch (code) {
      'pix_debito' => Icons.pix,
      'credito' => Icons.credit_card_outlined,
      'dinheiro' => Icons.payments_outlined,
      _ => Icons.help_outline,
    };

/// Botões de escolha da forma de recebimento, usados no lançamento
/// de venda e no registro de pagamento.
Widget _methodChips(
    {required String? selected,
    required ValueChanged<String?> onChanged,
    bool includeUnregistered = false}) {
  Widget chip(String? code, String label, IconData icon, Color color) =>
      ChoiceChip(
        label: Row(mainAxisSize: MainAxisSize.min, children: [
          Icon(icon, size: 16, color: color),
          const SizedBox(width: 5),
          Text(label),
        ]),
        selected: selected == code,
        selectedColor: color.withOpacity(.16),
        side: BorderSide(
            color: selected == code ? color.withOpacity(.65) : _line),
        showCheckmark: false,
        onSelected: (_) => onChanged(code),
      );
  return Wrap(spacing: 8, runSpacing: 8, children: [
    for (final method in _paymentMethods)
      chip(method.code, method.label, method.icon, method.color),
    if (includeUnregistered)
      chip(null, 'Sem forma registrada', Icons.help_outline,
          const Color(0xFF757575)),
  ]);
}
''', "modelos de venda/pagamento")

# Store: gravar a forma escolhida.
_rep190(r'''  void addSale(double amount, DateTime date) {
    sales.add(SaleRecord(
        id: DateTime.now().microsecondsSinceEpoch.toString(),
        amount: amount,
        date: _dateOnly(date)));
    save();
  }

  void updateSale(SaleRecord sale, double amount, DateTime date) {
    sale.amount = amount;
    sale.date = _dateOnly(date);
    save();
  }''', r'''  void addSale(double amount, DateTime date, {String? method}) {
    sales.add(SaleRecord(
        id: DateTime.now().microsecondsSinceEpoch.toString(),
        amount: amount,
        date: _dateOnly(date),
        method: _validMethod(method)));
    save();
  }

  void updateSale(SaleRecord sale, double amount, DateTime date,
      {String? method}) {
    sale.amount = amount;
    sale.date = _dateOnly(date);
    sale.method = _validMethod(method);
    save();
  }''', "addSale/updateSale")

_rep190(r'''  void pay(Debt debt, double amount, {DateTime? date}) {
    final before = debt.paid;
    debt.paid = (debt.paid + amount).clamp(0, debt.amount).toDouble();
    final applied = debt.paid - before;
    if (applied > 0) {
      debt.payments.add(PaymentRecord(amount: applied, date: date ?? DateTime.now()));
    }
    save();
  }''', r'''  void pay(Debt debt, double amount, {DateTime? date, String? method}) {
    final before = debt.paid;
    debt.paid = (debt.paid + amount).clamp(0, debt.amount).toDouble();
    final applied = debt.paid - before;
    if (applied > 0) {
      debt.payments.add(PaymentRecord(
          amount: applied,
          date: date ?? DateTime.now(),
          method: _validMethod(method)));
    }
    save();
  }''', "pay")

# Início nova: 4 cards coloridos, sem repetir valor em outra seção.
# Atalhos, Novo fiado/Novo cliente e aviso de backup continuam.
_dashboard190 = r'''class DashboardPage extends StatelessWidget {
  const DashboardPage(
      {super.key,
      required this.store,
      required this.onNavigate,
      required this.onOpenCustomers});
  final AppStore store;
  final ValueChanged<int> onNavigate;
  final ValueChanged<String> onOpenCustomers;

  /// Quanto entrou hoje numa forma de recebimento: vendas lançadas
  /// hoje nessa forma + pagamentos de fiado recebidos hoje nela.
  /// Venda/pagamento antigo sem forma não entra em card nenhum.
  double _receivedToday(String method, DateTime today) {
    final fromSales = store.sales
        .where((v) => v.method == method && _dateOnly(v.date) == today)
        .fold(0.0, (sum, v) => sum + v.amount);
    final fromPayments = store.debts.fold(
        0.0,
        (sum, d) =>
            sum +
            d.payments
                .where((p) =>
                    p.method == method && _dateOnly(p.date) == today)
                .fold(0.0, (s, p) => s + p.amount));
    return fromSales + fromPayments;
  }

  /// Card colorido principal da Início: ícone ao lado, rótulo, valor
  /// somado e linha de apoio. Tocar abre o relatório da categoria.
  Widget _moneyCard(
      {required IconData icon,
      required String label,
      required double value,
      required String support,
      required List<Color> colors,
      required VoidCallback onTap}) {
    return Container(
      decoration: BoxDecoration(
        gradient: LinearGradient(
            begin: Alignment.topLeft,
            end: Alignment.bottomRight,
            colors: colors),
        borderRadius: BorderRadius.circular(22),
        boxShadow: [
          BoxShadow(
              color: colors.last.withOpacity(.28),
              blurRadius: 14,
              offset: const Offset(0, 6))
        ],
      ),
      child: Material(
        color: Colors.transparent,
        borderRadius: BorderRadius.circular(22),
        child: InkWell(
          borderRadius: BorderRadius.circular(22),
          onTap: onTap,
          child: Padding(
            padding: const EdgeInsets.fromLTRB(14, 14, 12, 14),
            child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(children: [
                    Expanded(
                      child: Text(label,
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: const TextStyle(
                              color: Colors.white,
                              fontSize: 14,
                              fontWeight: FontWeight.w700)),
                    ),
                    const SizedBox(width: 6),
                    CircleAvatar(
                      radius: 17,
                      backgroundColor: Colors.white.withOpacity(.20),
                      child: Icon(icon, color: Colors.white, size: 19),
                    ),
                  ]),
                  const SizedBox(height: 8),
                  FittedBox(
                    fit: BoxFit.scaleDown,
                    alignment: Alignment.centerLeft,
                    child: Text(money.format(value),
                        maxLines: 1,
                        style: const TextStyle(
                            color: Colors.white,
                            fontSize: 24,
                            fontWeight: FontWeight.w800)),
                  ),
                  const SizedBox(height: 5),
                  Text(support,
                      maxLines: 2,
                      style: const TextStyle(
                          color: Colors.white70, fontSize: 12, height: 1.25)),
                ]),
          ),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final today = _dateOnly(DateTime.now());
    final open = store.debts.where((d) => d.balance > 0).toList();
    final openCustomers = open.map((d) => d.customerId).toSet().length;
    final overdueDebts =
        open.where((d) => d.status == 'Vencido').toList();
    final overdueCustomers =
        overdueDebts.map((d) => d.customerId).toSet().length;
    final needsBackup = store.lastBackupAt == null ||
        DateTime.now().difference(store.lastBackupAt!).inDays >= 7;
    void openMethodReport(String method) =>
        Navigator.of(context).push(MaterialPageRoute(
            builder: (_) => MethodReportPage(store: store, method: method)));
    return ListView(padding: const EdgeInsets.all(14), children: [
      // Quatro cards, um valor em cada um, sem repetir em outra seção:
      // verde Pix/Débito de hoje, laranja Fiado em aberto, vermelho
      // Vencidos (parte do fiado) e azul Cartão de crédito de hoje.
      Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Expanded(
            child: _moneyCard(
          icon: Icons.pix,
          label: 'Pix / Débito',
          value: _receivedToday('pix_debito', today),
          support: 'Recebido hoje\nToque para ver o relatório',
          colors: const [Color(0xFF055C2B), Color(0xFF0E9F4E)],
          onTap: () => openMethodReport('pix_debito'),
        )),
        const SizedBox(width: 10),
        Expanded(
            child: _moneyCard(
          icon: Icons.receipt_long_outlined,
          label: 'Fiado',
          value: store.totalReceivable,
          support: open.isEmpty
              ? 'Nenhum fiado em aberto'
              : '${open.length} ${open.length == 1 ? 'lançamento' : 'lançamentos'} em aberto\n'
                  '$openCustomers ${openCustomers == 1 ? 'cliente devendo' : 'clientes devendo'}',
          colors: const [Color(0xFFE65100), Color(0xFFFB8C00)],
          onTap: () => onOpenCustomers('abertos'),
        )),
      ]),
      const SizedBox(height: 10),
      Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Expanded(
            child: _moneyCard(
          icon: Icons.warning_amber_outlined,
          label: 'Vencidos',
          value: store.overdue,
          support: overdueDebts.isEmpty
              ? 'Nada vencido\nParte do fiado'
              : 'Parte do fiado\n${overdueDebts.length} ${overdueDebts.length == 1 ? 'lançamento' : 'lançamentos'} • '
                  '$overdueCustomers ${overdueCustomers == 1 ? 'cliente' : 'clientes'}',
          colors: const [Color(0xFFB71C1C), Color(0xFFE53935)],
          onTap: () => onOpenCustomers('atrasados'),
        )),
        const SizedBox(width: 10),
        Expanded(
            child: _moneyCard(
          icon: Icons.credit_card_outlined,
          label: 'Cartão de crédito',
          value: _receivedToday('credito', today),
          support: 'Recebido hoje\nToque para ver o relatório',
          colors: const [Color(0xFF0D47A1), Color(0xFF1E88E5)],
          onTap: () => openMethodReport('credito'),
        )),
      ]),
      const SizedBox(height: 18),
      const Text('Atalhos',
          style: TextStyle(
              fontSize: 17, fontWeight: FontWeight.w800, color: _ink)),
      const SizedBox(height: 10),
      Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Expanded(
            child: _shortcutCard(Icons.add, _brandGreen, 'Nova venda',
                () => _addSale(context, store))),
        const SizedBox(width: 10),
        Expanded(
            child: _shortcutCard(Icons.people_outline,
                const Color(0xFF1565C0), 'Clientes',
                () => onOpenCustomers('todos'))),
        const SizedBox(width: 10),
        Expanded(
            child: _shortcutCard(
                Icons.bar_chart_outlined,
                const Color(0xFF6A1B9A),
                'Relatórios',
                () => Navigator.of(context).push(MaterialPageRoute(
                    builder: (_) => ReportsPage(
                        store: store,
                        onNavigate: onNavigate,
                        onOpenCustomers: onOpenCustomers))))),
        const SizedBox(width: 10),
        Expanded(
            child: _shortcutCard(Icons.settings_outlined, _muted,
                'Configurações', () => onNavigate(3))),
      ]),
      const SizedBox(height: 10),
      Row(children: [
        Expanded(
          child: FilledButton.icon(
            onPressed: () => _addDebt(context, store),
            icon: const Icon(Icons.add_card, size: 19),
            label: const Text('Novo fiado'),
          ),
        ),
        const SizedBox(width: 10),
        Expanded(
          child: OutlinedButton.icon(
            onPressed: () => _addCustomer(context, store),
            icon: const Icon(Icons.person_add_alt, size: 19),
            label: const Text('Novo cliente'),
          ),
        ),
      ]),
      const SizedBox(height: 14),
      if (needsBackup)
        Container(
          decoration: BoxDecoration(
            color: const Color(0xFFFFF3E0),
            borderRadius: BorderRadius.circular(20),
            border: Border.all(color: const Color(0xFFFFE0B2)),
          ),
          child: ListTile(
            contentPadding:
                const EdgeInsets.symmetric(horizontal: 14, vertical: 6),
            leading: _softIconCircle(
                Icons.cloud_upload_outlined, const Color(0xFFEF6C00)),
            title: Text(
                store.lastBackupAt == null
                    ? 'Você ainda não fez backup'
                    : 'Último backup em ${dates.format(store.lastBackupAt!)}',
                style: const TextStyle(
                    fontSize: 14.5,
                    fontWeight: FontWeight.w800,
                    color: _ink)),
            subtitle: const Text(
                'Faça backup para não perder seus dados se trocar ou perder o celular.',
                style: TextStyle(fontSize: 12.5)),
            trailing: const Icon(Icons.chevron_right),
            onTap: () => onNavigate(3),
          ),
        )
      else
        Container(
          decoration: BoxDecoration(
            color: _brandLight,
            borderRadius: BorderRadius.circular(20),
            border: Border.all(color: const Color(0xFFB9D8C2)),
          ),
          child: ListTile(
            contentPadding:
                const EdgeInsets.symmetric(horizontal: 14, vertical: 2),
            leading: _softIconCircle(
                Icons.cloud_done_outlined, _brandGreen, radius: 20),
            title: Text(
                'Backup feito em ${dates.format(store.lastBackupAt!)}',
                style: const TextStyle(
                    fontSize: 13.5,
                    fontWeight: FontWeight.w700,
                    color: _brandDark)),
            trailing: const Icon(Icons.chevron_right, size: 20),
            onTap: () => onNavigate(3),
          ),
        ),
    ]);
  }
}

/// Menu de relatórios, aberto pelo atalho Relatórios. É aqui que
/// continuam alcançáveis os indicadores que saíram da Início para
/// não repetir valor: dinheiro, sem forma registrada, já recebido,
/// perto de vencer, a vencer e vendas do mês.
class ReportsPage extends StatelessWidget {
  const ReportsPage(
      {super.key,
      required this.store,
      required this.onNavigate,
      required this.onOpenCustomers});
  final AppStore store;
  final ValueChanged<int> onNavigate;
  final ValueChanged<String> onOpenCustomers;

  @override
  Widget build(BuildContext context) {
    void openMethod(String method) =>
        Navigator.of(context).push(MaterialPageRoute(
            builder: (_) => MethodReportPage(store: store, method: method)));
    void openCustomers(String filter) {
      Navigator.of(context).pop();
      onOpenCustomers(filter);
    }

    return Scaffold(
      appBar: AppBar(title: const Text('Relatórios')),
      body: ListView(padding: const EdgeInsets.all(14), children: [
        _actionTile(context, Icons.pix, 'Pix / Débito',
            'Vendas e pagamentos recebidos nessa forma',
            () => openMethod('pix_debito')),
        const SizedBox(height: 8),
        _actionTile(context, Icons.credit_card_outlined, 'Cartão de crédito',
            'Vendas e pagamentos recebidos no cartão',
            () => openMethod('credito')),
        const SizedBox(height: 8),
        _actionTile(context, Icons.payments_outlined, 'Dinheiro',
            'Recebido em dinheiro, sem card na Início',
            () => openMethod('dinheiro')),
        const SizedBox(height: 8),
        _actionTile(context, Icons.help_outline, 'Sem forma registrada',
            'Vendas e pagamentos antigos, de antes da forma de pagamento',
            () => openMethod('sem_forma')),
        const SizedBox(height: 8),
        _actionTile(context, Icons.bar_chart_outlined,
            'Vendas e recebimentos', 'Tudo junto, com a soma por forma',
            () => openMethod('todas')),
        const SizedBox(height: 8),
        _actionTile(
            context,
            Icons.check_circle_outline,
            'Pagamentos recebidos',
            'Já recebido de fiado: ${money.format(store.received)}',
            () => Navigator.of(context).push(MaterialPageRoute(
                builder: (_) => PaymentsPage(store: store)))),
        const SizedBox(height: 8),
        _actionTile(context, Icons.calendar_month_outlined, 'Perto de vencer',
            'Clientes com vencimento próximo ou hoje',
            () => openCustomers('perto')),
        const SizedBox(height: 8),
        _actionTile(context, Icons.event_available_outlined, 'A vencer',
            'Clientes em dia, com fiado a vencer',
            () => openCustomers('emdia')),
        const SizedBox(height: 8),
        _actionTile(context, Icons.point_of_sale_outlined, 'Vendas do mês',
            'Abre a aba Vendas com o relatório por período', () {
          Navigator.of(context).pop();
          onNavigate(1);
        }),
        const SizedBox(height: 8),
        _actionTile(context, Icons.people_outline, 'Clientes',
            '${store.customers.length} cliente(s) cadastrado(s)',
            () => openCustomers('todos')),
      ]),
    );
  }
}

/// Relatório de uma forma de recebimento: lista o que compõe a soma
/// do card (vendas + pagamentos de fiado), com navegação
/// Dia/Semana/Mês e compartilhamento em texto.
class MethodReportPage extends StatefulWidget {
  const MethodReportPage(
      {super.key, required this.store, required this.method});
  final AppStore store;

  /// 'pix_debito', 'credito', 'dinheiro', 'sem_forma' ou 'todas'.
  final String method;
  @override
  State<MethodReportPage> createState() => _MethodReportPageState();
}

class _MethodReportPageState extends State<MethodReportPage> {
  String _period = 'dia';
  DateTime _anchor = _dateOnly(DateTime.now());

  String get _title => widget.method == 'todas'
      ? 'Vendas e recebimentos'
      : _methodLabel(widget.method == 'sem_forma' ? null : widget.method);

  Color get _color => widget.method == 'todas'
      ? _brandGreen
      : _methodColor(widget.method == 'sem_forma' ? null : widget.method);

  ({DateTime start, DateTime end}) get _range {
    final a = _dateOnly(_anchor);
    switch (_period) {
      case 'semana':
        final monday = a.subtract(Duration(days: a.weekday - 1));
        return (start: monday, end: monday.add(const Duration(days: 7)));
      case 'mes':
        return (
          start: DateTime(a.year, a.month, 1),
          end: DateTime(a.year, a.month + 1, 1),
        );
      default:
        return (start: a, end: a.add(const Duration(days: 1)));
    }
  }

  String get _periodLabel {
    final range = _range;
    switch (_period) {
      case 'semana':
        final sunday = range.end.subtract(const Duration(days: 1));
        return '${dates.format(range.start)} a ${dates.format(sunday)}';
      case 'mes':
        final month = _monthNames[range.start.month - 1];
        return '${month[0].toUpperCase()}${month.substring(1)} de ${range.start.year}';
      default:
        return _saleDayLabel(range.start);
    }
  }

  bool get _isCurrentPeriod {
    final today = _dateOnly(DateTime.now());
    final range = _range;
    return !today.isBefore(range.start) && today.isBefore(range.end);
  }

  void _move(int direction) {
    setState(() {
      final a = _dateOnly(_anchor);
      switch (_period) {
        case 'semana':
          _anchor = a.add(Duration(days: 7 * direction));
          break;
        case 'mes':
          _anchor = DateTime(a.year, a.month + direction, 1);
          break;
        default:
          _anchor = a.add(Duration(days: direction));
      }
    });
  }

  bool _matches(String? method) =>
      widget.method == 'todas' ||
      method == widget.method ||
      (widget.method == 'sem_forma' && method == null);

  List<({DateTime date, double amount, String title, String subtitle, String? method})>
      get _entries {
    final range = _range;
    bool inRange(DateTime date) {
      final d = _dateOnly(date);
      return !d.isBefore(range.start) && d.isBefore(range.end);
    }

    final entries =
        <({DateTime date, double amount, String title, String subtitle, String? method})>[];
    for (final sale in widget.store.sales) {
      if (inRange(sale.date) && _matches(sale.method)) {
        entries.add((
          date: sale.date,
          amount: sale.amount,
          title: 'Venda',
          subtitle: _methodLabel(sale.method),
          method: sale.method
        ));
      }
    }
    for (final debt in widget.store.debts) {
      for (final payment in debt.payments) {
        if (inRange(payment.date) && _matches(payment.method)) {
          entries.add((
            date: payment.date,
            amount: payment.amount,
            title: 'Pagamento de fiado',
            subtitle:
                '${widget.store.customerName(debt.customerId)} • ${debt.description}',
            method: payment.method
          ));
        }
      }
    }
    entries.sort((a, b) => b.date.compareTo(a.date));
    return entries;
  }

  String _reportText(
      List<({DateTime date, double amount, String title, String subtitle, String? method})>
          entries,
      double total) {
    final buffer = StringBuffer()
      ..writeln(
          '*Relatório — $_title${widget.store.shopName.trim().isEmpty ? '' : ' — ${widget.store.shopName.trim()}'}*')
      ..writeln('Período: $_periodLabel')
      ..writeln('------------------------------');
    if (entries.isEmpty) {
      buffer.writeln('Nenhum recebimento neste período.');
    }
    final chronological = [...entries]
      ..sort((a, b) => a.date.compareTo(b.date));
    for (final entry in chronological) {
      buffer.writeln('${dates.format(entry.date)} — ${entry.title}'
          '${widget.method == 'todas' ? ' (${_methodLabel(entry.method)})' : ''}'
          ': ${money.format(entry.amount)}');
      if (entry.title == 'Pagamento de fiado') {
        buffer.writeln('  ${entry.subtitle}');
      }
    }
    buffer.writeln('------------------------------');
    if (widget.method == 'todas') {
      for (final code in <String?>['pix_debito', 'credito', 'dinheiro', null]) {
        final subtotal = entries
            .where((e) => e.method == code)
            .fold(0.0, (sum, e) => sum + e.amount);
        if (subtotal > 0) {
          buffer.writeln('${_methodLabel(code)}: ${money.format(subtotal)}');
        }
      }
    }
    buffer.writeln('*Total do período: ${money.format(total)}*');
    return buffer.toString().trim();
  }

  @override
  Widget build(BuildContext context) {
    return AnimatedBuilder(
      animation: widget.store,
      builder: (context, _) {
        final entries = _entries;
        final total = entries.fold(0.0, (sum, e) => sum + e.amount);
        return Scaffold(
          appBar: AppBar(title: Text(_title), actions: [
            IconButton(
              tooltip: 'Compartilhar relatório',
              icon: const Icon(Icons.share),
              onPressed: () => _shareTextDialog(
                  context, 'Relatório — $_title', _reportText(entries, total)),
            ),
          ]),
          body: ListView(
            padding: const EdgeInsets.fromLTRB(14, 14, 14, 32),
            children: [
              Container(
                width: double.infinity,
                padding: const EdgeInsets.all(16),
                decoration: BoxDecoration(
                  color: _color.withOpacity(.12),
                  borderRadius: BorderRadius.circular(20),
                  border: Border.all(color: _color.withOpacity(.35)),
                ),
                child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(children: [
                        _softIconCircle(
                            widget.method == 'todas'
                                ? Icons.bar_chart_outlined
                                : _methodIcon(widget.method == 'sem_forma'
                                    ? null
                                    : widget.method),
                            _color,
                            radius: 19),
                        const SizedBox(width: 10),
                        Expanded(
                          child: Text(
                              _period == 'dia' && _isCurrentPeriod
                                  ? 'Recebido hoje'
                                  : 'Total do período',
                              style: TextStyle(
                                  fontSize: 13,
                                  fontWeight: FontWeight.w700,
                                  color: _color)),
                        ),
                      ]),
                      const SizedBox(height: 8),
                      FittedBox(
                        fit: BoxFit.scaleDown,
                        alignment: Alignment.centerLeft,
                        child: Text(money.format(total),
                            maxLines: 1,
                            style: TextStyle(
                                fontSize: 27,
                                fontWeight: FontWeight.w800,
                                color: _color)),
                      ),
                      const SizedBox(height: 4),
                      Text(
                          entries.length == 1
                              ? '1 recebimento neste período'
                              : '${entries.length} recebimentos neste período',
                          style:
                              const TextStyle(fontSize: 12.5, color: _muted)),
                      if (widget.method == 'sem_forma') ...[
                        const SizedBox(height: 6),
                        const Text(
                            'São vendas e pagamentos antigos, de antes da '
                            'forma de pagamento. Edite uma venda na aba '
                            'Vendas para classificar.',
                            style: TextStyle(fontSize: 12.5, color: _muted)),
                      ],
                      if (widget.method == 'dinheiro') ...[
                        const SizedBox(height: 6),
                        const Text(
                            'Dinheiro não tem card na Início; aparece aqui '
                            'e no relatório de vendas.',
                            style: TextStyle(fontSize: 12.5, color: _muted)),
                      ],
                    ]),
              ),
              const SizedBox(height: 14),
              SegmentedButton<String>(
                segments: const [
                  ButtonSegment(value: 'dia', label: Text('Dia')),
                  ButtonSegment(value: 'semana', label: Text('Semana')),
                  ButtonSegment(value: 'mes', label: Text('Mês')),
                ],
                selected: {_period},
                onSelectionChanged: (selected) =>
                    setState(() => _period = selected.first),
              ),
              const SizedBox(height: 6),
              Row(children: [
                IconButton(
                  tooltip: 'Período anterior',
                  icon: const Icon(Icons.chevron_left),
                  onPressed: () => _move(-1),
                ),
                Expanded(
                  child: Text(_periodLabel,
                      textAlign: TextAlign.center,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: const TextStyle(
                          fontSize: 14.5, fontWeight: FontWeight.bold)),
                ),
                IconButton(
                  tooltip: 'Próximo período',
                  icon: const Icon(Icons.chevron_right),
                  onPressed: () => _move(1),
                ),
              ]),
              if (!_isCurrentPeriod)
                Align(
                  child: TextButton(
                    onPressed: () =>
                        setState(() => _anchor = _dateOnly(DateTime.now())),
                    child: const Text('Voltar para hoje'),
                  ),
                ),
              const SizedBox(height: 6),
              if (entries.isEmpty)
                _emptyState(Icons.receipt_long_outlined,
                    'Nenhum recebimento neste período',
                    'Quando entrar valor nessa forma, ele aparece aqui e soma no card.')
              else
                for (final entry in entries)
                  Card(
                    color: Colors.white,
                    child: ListTile(
                      leading: _softIconCircle(
                          entry.title == 'Venda'
                              ? Icons.point_of_sale_outlined
                              : Icons.payments_outlined,
                          _methodColor(entry.method),
                          radius: 19),
                      title: Text(entry.title,
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: const TextStyle(
                              fontSize: 14.5, fontWeight: FontWeight.w700)),
                      subtitle: Text(
                          '${dates.format(entry.date)} • ${entry.subtitle}',
                          maxLines: 2,
                          overflow: TextOverflow.ellipsis,
                          style: const TextStyle(fontSize: 12.5)),
                      trailing: Text(money.format(entry.amount),
                          style: const TextStyle(
                              fontSize: 14.5, fontWeight: FontWeight.w800)),
                    ),
                  ),
              const SizedBox(height: 12),
              OutlinedButton.icon(
                onPressed: () => _shareTextDialog(context,
                    'Relatório — $_title', _reportText(entries, total)),
                icon: const Icon(Icons.share),
                label: const Text('Compartilhar relatório'),
              ),
            ],
          ),
        );
      },
    );
  }
}

'''
_dashboard_pat190 = re.compile(
    r"class DashboardPage extends StatelessWidget \{.*?\n(?=/// Card branco de atalho)",
    re.S)
if not _dashboard_pat190.search(s):
    raise SystemExit("Bloco da Início não localizado (1.9.0).")
s = _dashboard_pat190.sub(lambda _m: _dashboard190, s, count=1)

# Filtro "Devendo" (só quem tem saldo), destino do card Fiado.
_rep190("      if (_filter == 'quitados' && group.balance > 0) continue;",
        "      if (_filter == 'quitados' && group.balance > 0) continue;\n"
        "      if (_filter == 'abertos' && group.balance <= 0) continue;",
        "filtro abertos")
_rep190("""              _filterChip('todos', 'Todos'),
              const SizedBox(width: 8),""",
        """              _filterChip('todos', 'Todos'),
              const SizedBox(width: 8),
              _filterChip('abertos', 'Devendo', _statusOrange),
              const SizedBox(width: 8),""",
        "chip Devendo")

# Lançar/editar venda: escolher como recebeu. Venda nova exige a
# escolha (sem padrão escondido); editar venda antiga pode manter
# "Sem forma registrada" ou classificar.
_rep190(r'''  var date = existing?.date ?? _dateOnly(DateTime.now());
  String? error;''',
        r'''  var date = existing?.date ?? _dateOnly(DateTime.now());
  String? method = existing?.method;
  String? error;''',
        "método no diálogo de venda")
_rep190(r'''        content: Column(mainAxisSize: MainAxisSize.min, children: [
          TextField(
            controller: value,''',
        r'''        content: SingleChildScrollView(
            child: Column(mainAxisSize: MainAxisSize.min, children: [
          TextField(
            controller: value,''',
        "rolagem no diálogo de venda")
_rep190(r'''              child: Text(dates.format(date)),
            ),
          ]),
          if (error != null)''',
        r'''              child: Text(dates.format(date)),
            ),
          ]),
          const SizedBox(height: 10),
          const Align(
            alignment: Alignment.centerLeft,
            child: Text('Como recebeu?',
                style: TextStyle(fontSize: 14, fontWeight: FontWeight.w700)),
          ),
          const SizedBox(height: 8),
          Align(
            alignment: Alignment.centerLeft,
            child: _methodChips(
              selected: method,
              includeUnregistered: existing != null,
              onChanged: (value) => setDialogState(() {
                method = value;
                error = null;
              }),
            ),
          ),
          const SizedBox(height: 6),
          if (error != null)''',
        "escolha de forma na venda")
_rep190(r'''            child: const Text('Salvar venda'),''',
        r'''            child: const Text('Salvar venda'),''',
        "botão salvar venda")
# Fecha o SingleChildScrollView aberto acima: o conteúdo termina
# antes de actions, com o fechamento da Column.
_rep190(r'''                  style: const TextStyle(color: Colors.red, fontSize: 13)),
            ),
        ]),
        actions: [
          TextButton(
              onPressed: () => Navigator.pop(dialogContext),
              child: const Text('Cancelar')),
          FilledButton(
            onPressed: () {
              final parsed = _parseMoneyInput(value.text);
              if (parsed == null || parsed <= 0) {
                setDialogState(
                    () => error = 'Coloque um valor maior que zero.');
                return;
              }
              if (existing == null) {
                store.addSale(parsed, date);
              } else {
                store.updateSale(existing, parsed, date);
              }
              Navigator.pop(dialogContext);
            },''',
        r'''                  style: const TextStyle(color: Colors.red, fontSize: 13)),
            ),
        ])),
        actions: [
          TextButton(
              onPressed: () => Navigator.pop(dialogContext),
              child: const Text('Cancelar')),
          FilledButton(
            onPressed: () {
              final parsed = _parseMoneyInput(value.text);
              if (parsed == null || parsed <= 0) {
                setDialogState(
                    () => error = 'Coloque um valor maior que zero.');
                return;
              }
              if (existing == null && method == null) {
                setDialogState(() => error =
                    'Escolha como recebeu: Pix / Débito, cartão de crédito ou dinheiro.');
                return;
              }
              if (existing == null) {
                store.addSale(parsed, date, method: method);
              } else {
                store.updateSale(existing, parsed, date, method: method);
              }
              Navigator.pop(dialogContext);
            },''',
        "salvar venda com forma")

# Registrar pagamento: forma opcional, para somar no card certo.
_rep190(r'''Future<({double amount, DateTime date})?> _paymentDialog(BuildContext context,
    {required String title, required double balance, String? subtitle}) async {
  final controller = TextEditingController(
      text: balance.toStringAsFixed(2).replaceAll('.', ','));
  DateTime date = DateTime.now();
  String? error;
  final result = await showDialog<({double amount, DateTime date})>(''',
        r'''Future<({double amount, DateTime date, String? method})?> _paymentDialog(
    BuildContext context,
    {required String title, required double balance, String? subtitle}) async {
  final controller = TextEditingController(
      text: balance.toStringAsFixed(2).replaceAll('.', ','));
  DateTime date = DateTime.now();
  String? method;
  String? error;
  final result =
      await showDialog<({double amount, DateTime date, String? method})>(''',
        "assinatura do diálogo de pagamento")
_rep190(r'''                  }, child: Text(dates.format(date))),
                ]),
                Container(
                  width: double.infinity,
                  padding:
                      const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
                  decoration: BoxDecoration(
                    color: _brandLight,''',
        r'''                  }, child: Text(dates.format(date))),
                ]),
                const SizedBox(height: 6),
                const Align(
                  alignment: Alignment.centerLeft,
                  child: Text('Como recebeu? (para somar no card da Início)',
                      style: TextStyle(
                          fontSize: 14, fontWeight: FontWeight.w700)),
                ),
                const SizedBox(height: 8),
                Align(
                  alignment: Alignment.centerLeft,
                  child: _methodChips(
                    selected: method,
                    onChanged: (value) => set(() => method = value),
                  ),
                ),
                const SizedBox(height: 10),
                Container(
                  width: double.infinity,
                  padding:
                      const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
                  decoration: BoxDecoration(
                    color: _brandLight,''',
        "escolha de forma no pagamento")
_rep190("                    Navigator.pop(ctx, (amount: value, date: date));",
        "                    Navigator.pop(\n"
        "                        ctx, (amount: value, date: date, method: method));",
        "retorno do pagamento com forma")
_rep190("  store.pay(debt, payment.amount, date: payment.date);",
        "  store.pay(debt, payment.amount,\n"
        "      date: payment.date, method: payment.method);",
        "pay por compra")
_rep190("    store.pay(debt, applied, date: payment.date);",
        "    store.pay(debt, applied, date: payment.date, method: payment.method);",
        "pay por cliente")
_rep190(r'''      _fullStatementText(store, customer,
          justPaid: applied, paidDate: payment.date),''',
        r'''      _fullStatementText(store, customer,
          justPaid: applied,
          paidDate: payment.date,
          justPaidMethod: payment.method),''',
        "relatório do pagamento por compra")
_rep190(r'''      _fullStatementText(store, customer,
          justPaid: totalApplied, paidDate: payment.date),''',
        r'''      _fullStatementText(store, customer,
          justPaid: totalApplied,
          paidDate: payment.date,
          justPaidMethod: payment.method),''',
        "relatório do pagamento por cliente")

# Relatório completo ao pagar: forma do pagamento nas linhas.
_rep190(r'''String _fullStatementText(AppStore store, Customer customer,
    {double? justPaid, DateTime? paidDate}) {''',
        r'''String _fullStatementText(AppStore store, Customer customer,
    {double? justPaid, DateTime? paidDate, String? justPaidMethod}) {''',
        "assinatura do relatório completo")
_rep190("  final payments = <({DateTime date, double amount})>[];",
        "  final payments = <({DateTime date, double amount, String? method})>[];",
        "pagamentos do relatório completo")
_rep190("      payments.add((date: p.date, amount: p.amount));",
        "      payments.add((date: p.date, amount: p.amount, method: p.method));",
        "forma no pagamento do relatório")
_rep190(r'''      ..writeln('Pagamento registrado: ${money.format(justPaid)}'
          '${paidDate == null ? '' : ' em ${dates.format(paidDate)}'}');''',
        r'''      ..writeln('Pagamento registrado: ${money.format(justPaid)}'
          '${paidDate == null ? '' : ' em ${dates.format(paidDate)}'}'
          '${justPaidMethod == null ? '' : ' (${_methodLabel(justPaidMethod)})'}');''',
        "forma no pagamento registrado")
_rep190(r'''    buffer.writeln('• ${dates.format(p.date)} — ${money.format(p.amount)}');''',
        r'''    buffer.writeln('• ${dates.format(p.date)} — ${money.format(p.amount)}'
        '${p.method == null ? '' : ' (${_methodLabel(p.method)})'}');''',
        "forma nas linhas de pagamento")

# Pagamentos recebidos e detalhe do cliente mostram a forma.
_rep190(r'''                            subtitle: Text(
                                '${dates.format(e.payment.date)} • ${e.debt.description}'),''',
        r'''                            subtitle: Text(
                                '${dates.format(e.payment.date)} • ${e.debt.description}'
                                '${e.payment.method == null ? '' : ' • ${_methodLabel(e.payment.method)}'}'),''',
        "forma em pagamentos recebidos")
_rep190(r'''                ...([...d.payments]..sort((a, b) => a.date.compareTo(b.date))).map((p) => Text(
                    'Pagamento em ${dates.format(p.date)}: ${money.format(p.amount)}',''',
        r'''                ...([...d.payments]..sort((a, b) => a.date.compareTo(b.date))).map((p) => Text(
                    'Pagamento em ${dates.format(p.date)}: ${money.format(p.amount)}'
                    '${p.method == null ? '' : ' (${_methodLabel(p.method)})'}',''',
        "forma no detalhe do cliente")

# Aba Vendas: forma em cada lançamento, soma por forma no cabeçalho
# de hoje e no relatório compartilhado.
_rep190(r'''        final todayTotal =
            todaySales.fold(0.0, (sum, v) => sum + v.amount);''',
        r'''        final todayTotal =
            todaySales.fold(0.0, (sum, v) => sum + v.amount);
        final todayParts = <String>[];
        for (final code in <String?>['pix_debito', 'credito', 'dinheiro', null]) {
          final subtotal = todaySales
              .where((v) => v.method == code)
              .fold(0.0, (sum, v) => sum + v.amount);
          if (subtotal > 0) {
            todayParts.add('${_methodLabel(code)}: ${money.format(subtotal)}');
          }
        }
        final todayBreakdown = todayParts.join(' • ');''',
        "soma por forma nas vendas de hoje")
_rep190(r'''                    Text(
                        todaySales.length == 1
                            ? '1 venda lançada hoje'
                            : '${todaySales.length} vendas lançadas hoje',
                        style: const TextStyle(color: Colors.white)),''',
        r'''                    Text(
                        todaySales.length == 1
                            ? '1 venda lançada hoje'
                            : '${todaySales.length} vendas lançadas hoje',
                        style: const TextStyle(color: Colors.white)),
                    if (todayBreakdown.isNotEmpty) ...[
                      const SizedBox(height: 4),
                      Text(todayBreakdown,
                          style: const TextStyle(
                              color: Colors.white70, fontSize: 12.5)),
                    ],''',
        "formas no cabeçalho de vendas")
_rep190(r'''    buffer
      ..writeln('------------------------------')
      ..writeln('*Total do período: ${money.format(total)}*');''',
        r'''    buffer.writeln('------------------------------');
    for (final code in <String?>['pix_debito', 'credito', 'dinheiro', null]) {
      final subtotal = sales
          .where((v) => v.method == code)
          .fold(0.0, (sum, v) => sum + v.amount);
      if (subtotal > 0) {
        buffer.writeln('${_methodLabel(code)}: ${money.format(subtotal)}');
      }
    }
    buffer.writeln('*Total do período: ${money.format(total)}*');''',
        "formas no relatório de vendas")
_rep190(r'''                              _softIconCircle(
                                  Icons.point_of_sale_outlined, _brandGreen,
                                  radius: 17),
                              const SizedBox(width: 10),
                              const Expanded(
                                child: Text('Venda',
                                    maxLines: 1,
                                    overflow: TextOverflow.ellipsis,
                                    style: TextStyle(fontSize: 14.5)),
                              ),''',
        r'''                              _softIconCircle(_methodIcon(sale.method),
                                  _methodColor(sale.method),
                                  radius: 17),
                              const SizedBox(width: 10),
                              Expanded(
                                child: Column(
                                    crossAxisAlignment:
                                        CrossAxisAlignment.start,
                                    children: [
                                      const Text('Venda',
                                          maxLines: 1,
                                          overflow: TextOverflow.ellipsis,
                                          style: TextStyle(fontSize: 14.5)),
                                      Text(_methodLabel(sale.method),
                                          maxLines: 1,
                                          overflow: TextOverflow.ellipsis,
                                          style: TextStyle(
                                              fontSize: 12,
                                              fontWeight: FontWeight.w700,
                                              color:
                                                  _methodColor(sale.method))),
                                    ]),
                              ),''',
        "forma no lançamento de venda")


# --- 1.9.1: linhas de totais abaixo dos 4 cards da Início.
# Linha 1 soma todas as vendas de hoje (todas as formas, inclusive
# sem forma registrada); linha 2 é o total geral pedido por ele,
# com a fórmula escrita: vendas de hoje + vencidos + fiado.
def _rep191(old, new, label):
    global s
    if old not in s:
        raise SystemExit(f"Trecho não localizado (1.9.1): {label}")
    s = s.replace(old, new, 1)


# Helper da linha de total e diálogo do detalhamento, dentro da
# DashboardPage, logo antes do build.
_rep191(
    """  @override
  Widget build(BuildContext context) {
    final today = _dateOnly(DateTime.now());
    final open = store.debts.where((d) => d.balance > 0).toList();""",
    """  /// Linha de total abaixo dos cards: ícone em círculo antes do
  /// texto, rótulo explicando o valor e valor em coluna própria,
  /// sem sobrepor o rótulo mesmo com valor grande.
  Widget _totalLine(
      {required IconData icon,
      required Color color,
      required String label,
      required String support,
      required double value,
      required VoidCallback onTap}) {
    return Material(
      color: Colors.transparent,
      child: InkWell(
        onTap: onTap,
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
          child: Row(children: [
            _softIconCircle(icon, color, radius: 19),
            const SizedBox(width: 10),
            Expanded(
              child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(label,
                        maxLines: 2,
                        style: const TextStyle(
                            fontSize: 14.5,
                            fontWeight: FontWeight.w800,
                            color: _ink)),
                    const SizedBox(height: 2),
                    Text(support,
                        maxLines: 3,
                        style: const TextStyle(
                            fontSize: 12, color: _muted, height: 1.3)),
                  ]),
            ),
            const SizedBox(width: 10),
            ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 150),
              child: FittedBox(
                fit: BoxFit.scaleDown,
                alignment: Alignment.centerRight,
                child: Text(money.format(value),
                    maxLines: 1,
                    softWrap: false,
                    style: TextStyle(
                        fontSize: 17,
                        fontWeight: FontWeight.w800,
                        color: color)),
              ),
            ),
            const SizedBox(width: 2),
            const Icon(Icons.chevron_right, size: 20, color: _muted),
          ]),
        ),
      ),
    );
  }

  /// Detalhamento do total geral: os três componentes rotulados e
  /// a fórmula, para a pessoa saber o que compõe o valor.
  void _showGrandTotal(BuildContext context, double salesToday) {
    Widget row(String label, double value, Color color,
            {bool bold = false}) =>
        Padding(
          padding: const EdgeInsets.symmetric(vertical: 5),
          child: Row(children: [
            Expanded(
                child: Text(label,
                    style: TextStyle(
                        fontSize: 14,
                        fontWeight:
                            bold ? FontWeight.w800 : FontWeight.w600,
                        color: _ink))),
            const SizedBox(width: 10),
            Text(money.format(value),
                maxLines: 1,
                softWrap: false,
                style: TextStyle(
                    fontSize: bold ? 17 : 14.5,
                    fontWeight: FontWeight.w800,
                    color: color)),
          ]),
        );
    showDialog<void>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        title: const Text('Total geral'),
        content: Column(mainAxisSize: MainAxisSize.min, children: [
          const Align(
            alignment: Alignment.centerLeft,
            child: Text('Vendas de hoje + Vencidos + Fiado',
                style: TextStyle(fontSize: 13, color: _muted)),
          ),
          const SizedBox(height: 6),
          row('Vendas de hoje', salesToday, _brandDark),
          row('Vencidos', store.overdue, const Color(0xFFC62828)),
          row('Fiado em aberto', store.totalReceivable,
              const Color(0xFFE65100)),
          const Divider(height: 18),
          row('Total geral',
              salesToday + store.overdue + store.totalReceivable, _ink,
              bold: true),
          const SizedBox(height: 8),
          const Text(
              'Os vencidos já fazem parte do fiado em aberto; '
              'eles entram na soma porque foi assim que o total '
              'foi pedido, com a fórmula escrita acima.',
              style: TextStyle(fontSize: 12, color: _muted, height: 1.35)),
        ]),
        actions: [
          TextButton(
              onPressed: () => Navigator.of(dialogContext).pop(),
              child: const Text('Fechar')),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final today = _dateOnly(DateTime.now());
    final open = store.debts.where((d) => d.balance > 0).toList();""",
    "helper das linhas de totais")

# Somas das linhas, calculadas no build da Início.
_rep191(
    """    void openMethodReport(String method) =>
        Navigator.of(context).push(MaterialPageRoute(
            builder: (_) => MethodReportPage(store: store, method: method)));""",
    """    void openMethodReport(String method) =>
        Navigator.of(context).push(MaterialPageRoute(
            builder: (_) => MethodReportPage(store: store, method: method)));
    // Todas as vendas lançadas hoje, de todas as formas (inclusive
    // as antigas sem forma registrada).
    final salesTodayList =
        store.sales.where((v) => _dateOnly(v.date) == today).toList();
    final salesTodayTotal =
        salesTodayList.fold(0.0, (sum, v) => sum + v.amount);
    // Total geral do jeito que ele pediu, com a fórmula escrita:
    // vendas de hoje + vencidos + fiado em aberto.
    final grandTotal =
        salesTodayTotal + store.overdue + store.totalReceivable;""",
    "somas das linhas de totais")

# Caixa com as duas linhas, logo abaixo dos cards e antes de Atalhos.
_rep191(
    """      const SizedBox(height: 18),
      const Text('Atalhos',""",
    """      const SizedBox(height: 12),
      Container(
        decoration: BoxDecoration(
          color: Colors.white,
          borderRadius: BorderRadius.circular(20),
          border: Border.all(color: const Color(0xFFDCE8DE)),
          boxShadow: [
            BoxShadow(
                color: Colors.black.withOpacity(.04),
                blurRadius: 10,
                offset: const Offset(0, 4))
          ],
        ),
        child: Column(children: [
          _totalLine(
            icon: Icons.shopping_cart_outlined,
            color: _brandDark,
            label: 'Total de vendas de hoje',
            support: salesTodayList.isEmpty
                ? 'Nenhuma venda lançada hoje • toque para abrir Vendas'
                : '${salesTodayList.length} ${salesTodayList.length == 1 ? 'venda lançada hoje' : 'vendas lançadas hoje'}, '
                    'todas as formas • toque para ver',
            value: salesTodayTotal,
            onTap: () => onNavigate(1),
          ),
          const Divider(height: 1, indent: 62, endIndent: 14),
          _totalLine(
            icon: Icons.summarize_outlined,
            color: _ink,
            label: 'Total geral',
            support: 'Vendas de hoje + Vencidos + Fiado\\n'
                '${money.format(salesTodayTotal)} + '
                '${money.format(store.overdue)} + '
                '${money.format(store.totalReceivable)}',
            value: grandTotal,
            onTap: () => _showGrandTotal(context, salesTodayTotal),
          ),
        ]),
      ),
      const SizedBox(height: 18),
      const Text('Atalhos',""",
    "caixa das linhas de totais")


# Conferências finais e versão 1.9.1 sincronizada.
for _needle190 in ("Pix / Débito", "Cartão de crédito", "Vencidos",
                   "Fiado", "Sem forma registrada", "Dinheiro",
                   "Como recebeu?", "MethodReportPage", "ReportsPage",
                   "Compra registrada", "Mensagem da última compra",
                   "Você ainda não fez backup", "Novo fiado",
                   "Novo cliente", "Atalhos",
                   "Total de vendas de hoje", "Total geral",
                   "Vendas de hoje + Vencidos + Fiado"):
    if _needle190 not in s:
        raise SystemExit(f"Melhoria não localizada (1.9.1): {_needle190}")
for _gone190 in ("Resumo de hoje", "Contas do fiado", "Total em fiado",
                 "_summaryCard", "_accountRow", "_monthReportText"):
    if _gone190 in s:
        raise SystemExit(f"Layout repetido ainda presente (1.9.1): {_gone190}")
if "'1.8.0'" not in s:
    raise SystemExit("Rótulo de versão não localizado (1.9.1).")
s = s.replace("'1.8.0'", "'1.9.1'")
_pubspec_190 = Path("pubspec.yaml")
_p190 = _pubspec_190.read_text()
if "version: 1.8.0+27" not in _p190:
    raise SystemExit("Versão do pubspec não localizada (1.9.1).")
_pubspec_190.write_text(_p190.replace("version: 1.8.0+27", "version: 1.9.1+29", 1))

main.write_text(s)
print("Versão 1.9.1: linhas de totais abaixo dos cards da Início "
      "(total de vendas de hoje e total geral = vendas de hoje + "
      "vencidos + fiado, com a fórmula escrita).")


# Versão 1.9.2: decisão dele em 2026-12-29 — tirar a promessa
# "sem limite de clientes". Plano registrado: grátis até 50 clientes;
# acima disso, Pro para cadastrar cliente novo (limite e assinatura só
# entram depois, com a Play Store/Play Billing; nos testes continua
# tudo liberado, sem bloqueio agora). Descrição curta nova no Sobre:
# "Fiado, vendas do dia e preço certo, grátis até 50 clientes."
# (59/80 caracteres). Sem mudança de dados/formato/fluxos.
for _needle192 in ("grátis até 50 clientes", "Compra registrada",
                   "Total de vendas de hoje", "Total geral",
                   "Pix / Débito", "Cartão de crédito"):
    if _needle192 not in s:
        raise SystemExit(f"Texto não localizado (1.9.2): {_needle192}")
for _gone192 in ("sem limite", "sem mensalidade"):
    if _gone192 in s:
        raise SystemExit(f"Promessa antiga ainda presente (1.9.2): {_gone192}")
if "'1.9.1'" not in s:
    raise SystemExit("Rótulo de versão não localizado (1.9.2).")
s = s.replace("'1.9.1'", "'1.9.2'")
_pubspec_192 = Path("pubspec.yaml")
_p192 = _pubspec_192.read_text()
if "version: 1.9.1+29" not in _p192:
    raise SystemExit("Versão do pubspec não localizada (1.9.2).")
_pubspec_192.write_text(_p192.replace("version: 1.9.1+29", "version: 1.9.2+30", 1))

main.write_text(s)
print("Versão 1.9.2: promessa de sem limite retirada; descrição nova "
      "grátis até 50 clientes (limite/Pro só depois, com a Play Store).")


# --- 1.9.3: tirar a data de vencimento da mensagem de compra do dia.
# Pedido vindo de testador em 2026-12-29: "tirar no envio das
# mensagens a data do vencimento. Deixar apenas data de vencimento no
# relatório e na mensagem de cobrança. A mensagem de compra diária ir
# do jeito que está tirando a data". Ou seja: a mensagem de compra
# ("Compra registrada" / "Mensagem da última compra") perde SOMENTE a
# linha "Vencimento: ..."; saudação, data da compra, item com
# quantidade x valor = total, valor da compra, saldo total em aberto,
# Pix e nome do estabelecimento ficam iguais. Relatório do cliente e
# mensagem de cobrança ficam como estão. Conferidas as outras
# mensagens enviáveis: o recibo de pagamento por compra mostrava
# "(vence ...)" no saldo restante e, por não ser relatório nem
# cobrança, também perde a data. Telas internas não mudam: o
# vencimento continua existindo e aparecendo no app.
def _rep193(old, new, label):
    global s
    if old not in s:
        raise SystemExit(f"Trecho não localizado (1.9.3): {label}")
    s = s.replace(old, new, 1)


# Mensagem de compra: remove só a linha do vencimento.
_rep193(
    "    ..writeln('Valor da compra: ${money.format(debt.amount)}')\n"
    "    ..writeln('Vencimento: ${dates.format(debt.due)}')\n"
    "    ..writeln('*Saldo total em aberto: '",
    "    ..writeln('Valor da compra: ${money.format(debt.amount)}')\n"
    "    ..writeln('*Saldo total em aberto: '",
    "linha de vencimento da mensagem de compra",
)
_rep193(
    "/// Mensagem da compra do dia: só a compra que acabou de ser lançada,\n"
    "/// com vencimento e o saldo total em aberto depois dela.",
    "/// Mensagem da compra do dia: só a compra que acabou de ser lançada,\n"
    "/// sem data de vencimento (pedido de testador em 2026-12-29; o\n"
    "/// vencimento fica no relatório e na cobrança), com o saldo total\n"
    "/// em aberto depois dela.",
    "comentário da mensagem de compra",
)

# Recibo de pagamento por compra: tira o "(vence ...)" do saldo
# restante, mantendo o restante da mensagem igual.
_rep193(
    "        ? 'Saldo restante desta compra: ${money.format(debt.balance)} (vence ${dates.format(debt.due)}).'",
    "        ? 'Saldo restante desta compra: ${money.format(debt.balance)}.'",
    "vencimento no recibo de pagamento por compra",
)

# Conferências: compra sem vencimento; cobrança e relatório intactos.
_sale193_start = s.index("String _saleText(")
_sale193_end = s.index("\n}\n", _sale193_start)
_sale193 = s[_sale193_start:_sale193_end]
if "Vencimento" in _sale193 or "debt.due" in _sale193:
    raise SystemExit("Mensagem de compra ainda mostra vencimento (1.9.3).")
for _needle193 in ("Compra registrada", "Enviar no WhatsApp",
                   "Mensagem da última compra", "Saldo total em aberto",
                   "Valor da compra", "com vencimento em",
                   "Relatório de cobrança"):
    if _needle193 not in s:
        raise SystemExit(f"Texto não localizado (1.9.3): {_needle193}")
if "(vence ${dates.format(debt.due)})" in s:
    raise SystemExit("Recibo ainda mostra vencimento (1.9.3).")
if "'1.9.2'" not in s:
    raise SystemExit("Rótulo de versão não localizado (1.9.3).")
s = s.replace("'1.9.2'", "'1.9.3'")
_pubspec_193 = Path("pubspec.yaml")
_p193 = _pubspec_193.read_text()
if "version: 1.9.2+30" not in _p193:
    raise SystemExit("Versão do pubspec não localizada (1.9.3).")
_pubspec_193.write_text(_p193.replace("version: 1.9.2+30", "version: 1.9.3+31", 1))

main.write_text(s)
print("Versão 1.9.3: mensagem de compra do dia sem data de vencimento "
      "(vencimento só no relatório e na cobrança; recibo por compra "
      "também sem a data).")


# --- 1.10.0: vários itens no Novo fiado + nome da empresa sem duplicar.
# Pedidos dele em 2026-12-31: (1) tirar o "Compra" pré-preenchido e
# deixar colocar várias compras/itens com quantidade, somando, salvando
# tudo junto com as informações; (2) na mensagem enviada o nome da
# empresa vinha duas vezes (topo e assinatura no final) — tirar o do
# final. Conferidas as outras mensagens: recibo por compra e recibo por
# cliente também tinham nome no cabeçalho e assinatura no final, então
# perdem a assinatura; cobrança só assina no final (uma vez, fica);
# relatórios só têm o nome no topo (fica).
# Dados: novo campo opcional 'items' no fiado. Fiado antigo sem o campo
# carrega como antes; backup antigo restaura; backup novo guarda os
# itens e um app antigo lendo esse backup ignora o campo extra.
def _rep110(old, new, label):
    global s
    if old not in s:
        raise SystemExit(f"Trecho não localizado (1.10.0): {label}")
    s = s.replace(old, new, 1)


# Modelo: item da compra e lista opcional de itens no fiado.
_rep110(
    "class Debt {\n"
    "  Debt({required this.id, required this.customerId, required this.description,\n"
    "    required this.amount, required this.due, this.paid = 0, this.purchaseDate,\n"
    "    this.quantity, this.unitPrice});",
    "/// Um item de uma compra fiada: descrição, quantidade e valor de\n"
    "/// cada um. O subtotal é quantidade x valor, arredondado em centavos.\n"
    "class DebtItem {\n"
    "  DebtItem({required this.description, required this.quantity,\n"
    "      required this.unitPrice});\n"
    "  String description;\n"
    "  double quantity;\n"
    "  double unitPrice;\n"
    "  double get subtotal => (quantity * unitPrice * 100).round() / 100;\n"
    "  Map<String, dynamic> toJson() => {'description': description,\n"
    "      'quantity': quantity, 'unitPrice': unitPrice};\n"
    "  factory DebtItem.fromJson(Map<String, dynamic> j) => DebtItem(\n"
    "      description: (j['description'] ?? 'Item').toString(),\n"
    "      quantity: (j['quantity'] as num?)?.toDouble() ?? 0,\n"
    "      unitPrice: (j['unitPrice'] as num?)?.toDouble() ?? 0);\n"
    "}\n"
    "\n"
    "class Debt {\n"
    "  Debt({required this.id, required this.customerId, required this.description,\n"
    "    required this.amount, required this.due, this.paid = 0, this.purchaseDate,\n"
    "    this.quantity, this.unitPrice, List<DebtItem>? items})\n"
    "      : items = items ?? <DebtItem>[];",
    "modelo de itens")
_rep110(
    "  double? quantity;\n  double? unitPrice;\n  final List<PaymentRecord> payments = [];",
    "  double? quantity;\n  double? unitPrice;\n"
    "  /// Itens da compra (1.10.0). Vazio nos fiados antigos, que só têm\n"
    "  /// descrição/quantidade/valor de cada um nos campos acima.\n"
    "  List<DebtItem> items;\n"
    "  final List<PaymentRecord> payments = [];",
    "campo items no fiado")
_rep110(
    "    'quantity': quantity, 'unitPrice': unitPrice,\n"
    "    'payments': payments.map((p) => p.toJson()).toList()};",
    "    'quantity': quantity, 'unitPrice': unitPrice,\n"
    "    'items': items.map((i) => i.toJson()).toList(),\n"
    "    'payments': payments.map((p) => p.toJson()).toList()};",
    "items no toJson")
_rep110(
    "    quantity: (j['quantity'] as num?)?.toDouble(),\n"
    "    unitPrice: (j['unitPrice'] as num?)?.toDouble())",
    "    quantity: (j['quantity'] as num?)?.toDouble(),\n"
    "    unitPrice: (j['unitPrice'] as num?)?.toDouble(),\n"
    "    items: ((j['items'] as List?) ?? const [])\n"
    "        .whereType<Map>()\n"
    "        .map((x) => DebtItem.fromJson(Map<String, dynamic>.from(x)))\n"
    "        .where((i) => i.quantity > 0 && i.unitPrice > 0)\n"
    "        .toList())",
    "items no fromJson")
_rep110(
    "  Debt addDebt(String customerId, String description, double amount, DateTime due,\n"
    "      {DateTime? purchaseDate, double? quantity, double? unitPrice}) {\n"
    "    final debt = Debt(id: DateTime.now().microsecondsSinceEpoch.toString(),\n"
    "      customerId: customerId, description: description, amount: amount, due: due,\n"
    "      purchaseDate: purchaseDate ?? DateTime.now(),\n"
    "      quantity: quantity, unitPrice: unitPrice);",
    "  Debt addDebt(String customerId, String description, double amount, DateTime due,\n"
    "      {DateTime? purchaseDate, double? quantity, double? unitPrice,\n"
    "      List<DebtItem>? items}) {\n"
    "    final debt = Debt(id: DateTime.now().microsecondsSinceEpoch.toString(),\n"
    "      customerId: customerId, description: description, amount: amount, due: due,\n"
    "      purchaseDate: purchaseDate ?? DateTime.now(),\n"
    "      quantity: quantity, unitPrice: unitPrice, items: items);",
    "addDebt com itens")
_rep110(
    "  void updateDebt(Debt debt, {required String description, required double amount,\n"
    "      required DateTime due, DateTime? purchaseDate,\n"
    "      double? quantity, double? unitPrice}) {\n"
    "    debt.description = description;\n"
    "    debt.amount = amount < debt.paid ? debt.paid : amount;\n"
    "    debt.due = due;\n"
    "    debt.purchaseDate = purchaseDate;\n"
    "    debt.quantity = quantity;\n"
    "    debt.unitPrice = unitPrice;",
    "  void updateDebt(Debt debt, {required String description, required double amount,\n"
    "      required DateTime due, DateTime? purchaseDate,\n"
    "      double? quantity, double? unitPrice, List<DebtItem>? items}) {\n"
    "    debt.description = description;\n"
    "    debt.amount = amount < debt.paid ? debt.paid : amount;\n"
    "    debt.due = due;\n"
    "    debt.purchaseDate = purchaseDate;\n"
    "    debt.quantity = quantity;\n"
    "    debt.unitPrice = unitPrice;\n"
    "    if (items != null) debt.items = items;",
    "updateDebt com itens")

# Linhas de itens: um item por linha, com a conta completa. Quando o
# valor mostrado é o saldo (compra parcialmente paga), a última linha
# reconcilia com o saldo para o total bater com o relatório.
_items110_start = s.index("/// Linhas de uma compra:")
_items110_end = s.index("/// Compras agrupadas por dia:", _items110_start)
s = s[:_items110_start] + '''/// Linhas de uma compra: um item por linha, com a conta
/// "• 2 x sabonete (2 x R$ 14,00 = R$ 28,00)". Fiado antigo sem itens
/// usa quantidade/valor de cada um; descrição antiga com itens
/// separados por vírgula+espaço quebra em linhas, sem partir valores
/// como "14,00". Se o valor exibido for o saldo (pagamento parcial),
/// a linha final mostra esse saldo para reconciliar com o total.
List<String> _debtItemLines(Debt d, double value,
    {bool showBalance = true}) {
  String itemLine(String desc, double qty, double unit, double subtotal) =>
      '• ${_fmtQuantity(qty)} x $desc '
      '(${_fmtQuantity(qty)} x ${money.format(unit)} = '
      '${money.format(subtotal)})';
  final lines = <String>[];
  if (d.items.isNotEmpty) {
    for (final item in d.items) {
      final desc =
          item.description.trim().isEmpty ? 'Item' : item.description.trim();
      lines.add(itemLine(desc, item.quantity, item.unitPrice, item.subtotal));
    }
  } else if (d.quantity != null && d.unitPrice != null) {
    final desc = d.description.trim().isEmpty ? 'Item' : d.description.trim();
    lines.add(itemLine(desc, d.quantity!, d.unitPrice!, d.amount));
  } else {
    final items = d.description
        .split(', ')
        .map((item) => item.trim())
        .where((item) => item.isNotEmpty)
        .toList();
    if (items.isEmpty) {
      lines.add('• Item — ${money.format(value)}');
      return lines;
    }
    if (items.length == 1) {
      lines.add('• ${items.first} — ${money.format(value)}');
      return lines;
    }
    lines.addAll(items.map((item) => '• $item'));
    lines.add('Valor: ${money.format(value)}');
    return lines;
  }
  if (showBalance && (value - d.amount).abs() > 0.005) {
    lines.add('Saldo desta compra: ${money.format(value)}');
  }
  return lines;
}

''' + s[_items110_end:]

# Cobrança de uma compra: lista os itens (nome da empresa só assina no
# final, uma vez — fica como está).
_rep110(
    "    buffer.writeln('Referente a: ${debt.description}'\n"
    "        '${debt.purchaseDate == null ? '' : ' (compra em ${dates.format(debt.purchaseDate!)})'}.');",
    "    buffer.writeln('Referente a: ${debt.description}'\n"
    "        '${debt.purchaseDate == null ? '' : ' (compra em ${dates.format(debt.purchaseDate!)})'}.');\n"
    "    for (final line in _debtItemLines(debt, debt.amount, showBalance: false)) {\n"
    "      buffer.writeln(line);\n"
    "    }",
    "itens na cobrança")

# Mensagem de compra: itens um por linha e sem assinatura duplicada
# (o nome fica só no topo).
_sale110_start = s.index("String _saleText(")
_sale110_end = s.index("\n}\n", _sale110_start)
_sale110 = s[_sale110_start:_sale110_end]
_sale110_old_items = """  if (debt.quantity != null && debt.unitPrice != null) {
    final desc =
        debt.description.trim().isEmpty ? 'Compra' : debt.description.trim();
    buffer.writeln('• ${_fmtQuantity(debt.quantity!)} x $desc'
        ' (${_fmtQuantity(debt.quantity!)} x '
        '${money.format(debt.unitPrice!)} = ${money.format(debt.amount)})');
  } else {
    for (final line in _debtItemLines(debt, debt.amount)) {
      buffer.writeln(line);
    }
  }"""
if _sale110_old_items not in _sale110:
    raise SystemExit("Itens da mensagem de compra não localizados (1.10.0).")
_sale110 = _sale110.replace(
    _sale110_old_items,
    "  for (final line in _debtItemLines(debt, debt.amount)) {\n"
    "    buffer.writeln(line);\n"
    "  }",
    1)
_sale110_sign = ("  if (store.shopName.trim().isNotEmpty) {\n"
                 "    buffer.writeln('— ${store.shopName.trim()}');\n"
                 "  }\n")
if _sale110_sign not in _sale110:
    raise SystemExit("Assinatura da mensagem de compra não localizada (1.10.0).")
_sale110 = _sale110.replace(_sale110_sign, "", 1)
s = s[:_sale110_start] + _sale110 + s[_sale110_end:]

# Recibo por compra: itens listados e sem assinatura duplicada (o nome
# já vai no cabeçalho do recibo).
_receipt110_start = s.index("String _receiptText(")
_receipt110_end = s.index("\n}\n", _receipt110_start)
_receipt110 = s[_receipt110_start:_receipt110_end]
_receipt110_ref = ("        'em ${dates.format(date ?? DateTime.now())}, referente a: ${debt.description}.')")
if _receipt110_ref not in _receipt110:
    raise SystemExit("Referência do recibo não localizada (1.10.0).")
_receipt110 = _receipt110.replace(
    _receipt110_ref,
    _receipt110_ref + "\n"
    "    ..writeAll(_debtItemLines(debt, debt.amount, showBalance: false)\n"
    "        .map((line) => '$line\\n'))",
    1)
if _sale110_sign not in _receipt110:
    raise SystemExit("Assinatura do recibo não localizada (1.10.0).")
_receipt110 = _receipt110.replace(_sale110_sign, "", 1)
s = s[:_receipt110_start] + _receipt110 + s[_receipt110_end:]

# Recibo por cliente: itens de cada compra e sem assinatura duplicada.
_creceipt110_start = s.index("String _customerReceiptText(")
_creceipt110_end = s.index("\n}\n", _creceipt110_start)
_creceipt110 = s[_creceipt110_start:_creceipt110_end]
_creceipt110_part = """    buffer.writeln('• ${part.debt.description}: ${money.format(part.applied)}'
        '${part.debt.balance > 0 ? ' (saldo desta compra: ${money.format(part.debt.balance)})' : ' (quitada)'}');"""
if _creceipt110_part not in _creceipt110:
    raise SystemExit("Compra do recibo por cliente não localizada (1.10.0).")
_creceipt110 = _creceipt110.replace(
    _creceipt110_part,
    _creceipt110_part + "\n"
    "    for (final line\n"
    "        in _debtItemLines(part.debt, part.debt.amount, showBalance: false)) {\n"
    "      buffer.writeln('  $line');\n"
    "    }",
    1)
if _sale110_sign not in _creceipt110:
    raise SystemExit("Assinatura do recibo por cliente não localizada (1.10.0).")
_creceipt110 = _creceipt110.replace(_sale110_sign, "", 1)
s = s[:_creceipt110_start] + _creceipt110 + s[_creceipt110_end:]

# Detalhe do cliente: itens da compra visíveis no card, um por linha.
_rep110(
    "                if (d.purchaseDate != null)\n"
    "                  Text('Compra em ${dates.format(d.purchaseDate!)}',\n"
    "                      style: const TextStyle(\n"
    "                          color: Colors.black54, fontSize: 13)),",
    "                if (d.purchaseDate != null)\n"
    "                  Text('Compra em ${dates.format(d.purchaseDate!)}',\n"
    "                      style: const TextStyle(\n"
    "                          color: Colors.black54, fontSize: 13)),\n"
    "                if (d.items.isNotEmpty)\n"
    "                  ..._debtItemLines(d, d.amount, showBalance: false).map(\n"
    "                      (line) => Text(line,\n"
    "                          style: const TextStyle(\n"
    "                              color: Colors.black54, fontSize: 13))),",
    "itens no detalhe do cliente")

# Diálogos Novo fiado e Editar fiado com vários itens. O campo de
# produto começa vazio (sem o "Compra" pré-preenchido); descrição em
# branco vira o rótulo neutro "Item" no registro e nas mensagens.
# Quantidade começa vazia e é obrigatória em cada item; erro aparece
# dentro do diálogo sem descartar itens já adicionados nem o digitado.
_add110_start = s.index("\nFuture<void> _addDebt(")
_add110_end = s.index("\nFuture<double?> _amountDialog", _add110_start)
s = s[:_add110_start + 1] + r'''/// Rascunho de um item nos diálogos de fiado (Novo/Editar).
class _DebtItemDraft {
  _DebtItemDraft({String description = '', String quantity = '',
      String unitPrice = ''})
      : description = TextEditingController(text: description),
        quantity = TextEditingController(text: quantity),
        unitPrice = TextEditingController(text: unitPrice);
  final TextEditingController description;
  final TextEditingController quantity;
  final TextEditingController unitPrice;

  double? get qtyValue => _parseMoneyInput(quantity.text);
  double? get unitValue => _parseMoneyInput(unitPrice.text);
  double? get subtotal {
    final qty = qtyValue;
    final unit = unitValue;
    if (qty == null || unit == null || qty <= 0 || unit <= 0) return null;
    return (qty * unit * 100).round() / 100;
  }

  void dispose() {
    description.dispose();
    quantity.dispose();
    unitPrice.dispose();
  }
}

double _draftsTotal(List<_DebtItemDraft> drafts) =>
    drafts.fold(0.0, (sum, d) => sum + (d.subtotal ?? 0));

/// Erro do primeiro item inválido, ou null se todos estão completos.
/// Não apaga nada do que foi digitado nem os itens já adicionados.
String? _draftsError(List<_DebtItemDraft> drafts) {
  if (drafts.isEmpty) return 'Adicione pelo menos um item.';
  for (var i = 0; i < drafts.length; i++) {
    final qty = drafts[i].qtyValue;
    final unit = drafts[i].unitValue;
    if (qty == null || qty <= 0) {
      return 'Informe a quantidade do item ${i + 1}, por exemplo 2.';
    }
    if (unit == null || unit <= 0) {
      return 'Informe o valor de cada um do item ${i + 1}, por exemplo 14,00.';
    }
  }
  return null;
}

List<DebtItem> _draftsToItems(List<_DebtItemDraft> drafts) => [
      for (final d in drafts)
        DebtItem(
          description: d.description.text.trim().isEmpty
              ? 'Item'
              : d.description.text.trim(),
          quantity: d.qtyValue!,
          unitPrice: d.unitValue!,
        )
    ];

/// Lista de itens editável: um cartão por item, com a conta do item,
/// botão de remover (quando há mais de um), botão para adicionar outro
/// item e o total geral somando conforme digita/adiciona.
Widget _debtItemsEditor({
  required List<_DebtItemDraft> drafts,
  required VoidCallback onChanged,
  required VoidCallback onAdd,
  required void Function(int index) onRemove,
}) {
  final total = _draftsTotal(drafts);
  final complete = _draftsError(drafts) == null;
  return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
    for (var i = 0; i < drafts.length; i++) ...[
      Container(
        width: double.infinity,
        padding: const EdgeInsets.fromLTRB(12, 8, 12, 12),
        decoration: BoxDecoration(
          color: Colors.white,
          borderRadius: BorderRadius.circular(14),
          border: Border.all(color: _line),
        ),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Row(children: [
            Expanded(
              child: Text('Item ${i + 1}',
                  style: const TextStyle(
                      fontSize: 13.5, fontWeight: FontWeight.w800)),
            ),
            if (drafts.length > 1)
              IconButton(
                tooltip: 'Remover item ${i + 1}',
                visualDensity: VisualDensity.compact,
                onPressed: () => onRemove(i),
                icon: const Icon(Icons.delete_outline, color: Colors.red),
              ),
          ]),
          TextField(
            controller: drafts[i].description,
            textCapitalization: TextCapitalization.sentences,
            onChanged: (_) => onChanged(),
            decoration: const InputDecoration(
                labelText: 'Produto / descrição',
                hintText: 'Ex.: sabonete'),
          ),
          Row(children: [
            Expanded(
              child: TextField(
                controller: drafts[i].quantity,
                onTap: () => drafts[i].quantity.selection = TextSelection(
                    baseOffset: 0,
                    extentOffset: drafts[i].quantity.text.length),
                keyboardType:
                    const TextInputType.numberWithOptions(decimal: true),
                onChanged: (_) => onChanged(),
                decoration: const InputDecoration(
                    labelText: 'Quantidade', hintText: 'Ex.: 2'),
              ),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: TextField(
                controller: drafts[i].unitPrice,
                onTap: () => drafts[i].unitPrice.selection = TextSelection(
                    baseOffset: 0,
                    extentOffset: drafts[i].unitPrice.text.length),
                keyboardType:
                    const TextInputType.numberWithOptions(decimal: true),
                onChanged: (_) => onChanged(),
                decoration: const InputDecoration(
                    labelText: 'Valor de cada um (R\$)',
                    hintText: 'Ex.: 14,00',
                    prefixText: 'R\$ '),
              ),
            ),
          ]),
          const SizedBox(height: 6),
          Text(
            drafts[i].subtotal == null
                ? 'Informe a quantidade e o valor de cada um.'
                : '${_fmtQuantity(drafts[i].qtyValue!)} x '
                    '${money.format(drafts[i].unitValue!)} = '
                    '${money.format(drafts[i].subtotal!)}',
            style: const TextStyle(
                fontSize: 13,
                fontWeight: FontWeight.w700,
                color: _brandDark),
          ),
        ]),
      ),
      const SizedBox(height: 10),
    ],
    Align(
      alignment: Alignment.centerLeft,
      child: OutlinedButton.icon(
        onPressed: onAdd,
        icon: const Icon(Icons.add),
        label: const Text('Adicionar outro item'),
      ),
    ),
    const SizedBox(height: 12),
    Container(
      width: double.infinity,
      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
      decoration: BoxDecoration(
        color: _brandLight,
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: const Color(0xFFB9D8C2)),
      ),
      child: Row(children: [
        const Icon(Icons.receipt_long_outlined, color: _brandDark),
        const SizedBox(width: 10),
        Expanded(
          child: Text(
            complete
                ? 'Total da compra: ${money.format(total)}'
                : 'Total da compra: complete os itens para somar'
                    '${total > 0 ? ' (já somados: ${money.format(total)})' : ''}.',
            style: const TextStyle(
                fontSize: 14.5,
                fontWeight: FontWeight.w800,
                color: _brandDark),
          ),
        ),
      ]),
    ),
  ]);
}

Future<void> _addDebt(BuildContext context, AppStore store, {String? initialCustomerId}) async {
  if (store.customers.isEmpty) {
    ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Cadastre um cliente primeiro ou escolha um contato.')));
  }
  final drafts = <_DebtItemDraft>[_DebtItemDraft()];
  String? customer = store.customers.any((c) => c.id == initialCustomerId)
      ? initialCustomerId
      : (store.customers.isEmpty ? null : store.customers.first.id);
  final today = DateTime.now();
  DateTime purchaseDate = DateTime(today.year, today.month, today.day);
  DateTime due = DateTime.now().add(const Duration(days: 7));

  Future<void> chooseDebtContact(BuildContext dialogContext, StateSetter setDialog) async {
    try {
      // Ver chooseContact: sem pedir READ_CONTACTS em runtime, o plugin
      // consulta a agenda sem permissão e o Android mata o app.
      final granted = await FlutterContacts.requestPermission(readonly: true);
      if (!dialogContext.mounted) return;
      if (!granted) {
        ScaffoldMessenger.of(context).showSnackBar(const SnackBar(
          content: Text('Permissão de contatos negada. Para buscar na agenda, permita o acesso aos contatos ou cadastre o cliente manualmente.')));
        return;
      }
      final Contact? selected = await FlutterContacts.openExternalPick();
      if (!dialogContext.mounted || selected == null) return;
      var contact = selected;
      if (contact.phones.isEmpty) {
        final full = await FlutterContacts.getContact(contact.id, withProperties: true);
        if (!dialogContext.mounted) return;
        if (full != null) contact = full;
      }
      if (contact.phones.isEmpty) {
        ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Esse contato não tem telefone cadastrado.')));
        return;
      }
      String normalize(String value) => value.replaceAll(RegExp(r'[^0-9]'), '');
      final phone = contact.phones.first.number;
      final normalizedPhone = normalize(phone);
      var existing = store.customers.where((c) =>
        normalizedPhone.isNotEmpty && normalize(c.phone) == normalizedPhone).toList();
      if (existing.isNotEmpty) {
        setDialog(() => customer = existing.first.id);
      } else {
        store.addCustomer(contact.displayName, phone);
        if (store.customers.isNotEmpty) setDialog(() => customer = store.customers.last.id);
      }
    } catch (error) {
      if (context.mounted) ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Não foi possível abrir os contatos: $error')));
    }
  }

  String? formError;
  final ok = await showDialog<bool>(context: context, builder: (ctx) => StatefulBuilder(builder: (ctx, set) {
    return AlertDialog(
    insetPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 24),
    title: const Text('Novo fiado'),
    content: SingleChildScrollView(child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.start, children: [
      const Text('Cliente', style: TextStyle(fontWeight: FontWeight.w600)),
      const SizedBox(height: 6),
      DropdownButtonFormField<String>(
        value: customer,
        isExpanded: true,
        hint: const Text('Escolha um cliente'),
        decoration: const InputDecoration(
          helperText: 'Toque para escolher quem comprou fiado'),
        items: store.customers.map((c) => DropdownMenuItem(value: c.id, child: Text(c.name, overflow: TextOverflow.ellipsis))).toList(),
        onChanged: (v) { if (v != null) set(() { customer = v; formError = null; }); }),
      Align(alignment: Alignment.centerLeft, child: TextButton.icon(
        onPressed: () => chooseDebtContact(ctx, set),
        icon: const Icon(Icons.contacts_outlined),
        label: const Text('Buscar nos contatos do celular'),
      )),
      _debtItemsEditor(
        drafts: drafts,
        onChanged: () => set(() => formError = null),
        onAdd: () => set(() {
          drafts.add(_DebtItemDraft());
          formError = null;
        }),
        onRemove: (index) => set(() {
          drafts.removeAt(index).dispose();
          formError = null;
        }),
      ),
      if (formError != null) Padding(
        padding: const EdgeInsets.only(top: 10),
        child: Text(formError!, style: const TextStyle(color: Colors.red, fontWeight: FontWeight.w600))),
      const SizedBox(height: 10),
      Row(children: [const Text('Data da compra: '), TextButton(onPressed: () async {
        final d = await showDatePicker(context: ctx, initialDate: purchaseDate,
          firstDate: DateTime.now().subtract(const Duration(days: 3650)),
          lastDate: DateTime.now());
        if (d != null) set(() => purchaseDate = d);
      }, child: Text(dates.format(purchaseDate)))]),
      Row(children: [const Text('Vencimento: '), TextButton(onPressed: () async {
        final d = await showDatePicker(context: ctx, initialDate: due,
          firstDate: DateTime.now().subtract(const Duration(days: 365)),
          lastDate: DateTime.now().add(const Duration(days: 3650)));
        if (d != null) set(() => due = d);
      }, child: Text(dates.format(due)))])
    ])),
    actions: [TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancelar')),
      FilledButton(onPressed: () {
        if (customer == null) {
          set(() => formError = 'Escolha um cliente ou busque nos contatos do celular.');
          return;
        }
        final error = _draftsError(drafts);
        if (error != null) {
          set(() => formError = error);
          return;
        }
        Navigator.pop(ctx, true);
      }, child: const Text('Salvar fiado'))]);
  }));
  if (ok == true && customer != null && _draftsError(drafts) == null) {
    final items = _draftsToItems(drafts);
    final value = items.fold(0.0, (sum, item) => sum + item.subtotal);
    final summary = items.map((item) => item.description).join(', ');
    final debt = store.addDebt(customer!, summary, value, due,
        purchaseDate: purchaseDate,
        quantity: items.length == 1 ? items.first.quantity : null,
        unitPrice: items.length == 1 ? items.first.unitPrice : null,
        items: items);
    if (context.mounted) {
      final matches = store.customers.where((c) => c.id == customer);
      if (matches.isNotEmpty) {
        await _showSaleMessageDialog(context, store, matches.first, debt);
      }
    }
  }
  for (final draft in drafts) {
    draft.dispose();
  }
}
''' + s[_add110_end:]

_edit110_start = s.index("\nFuture<void> _editDebt(")
_edit110_end = s.index("\nFuture<void> _editCustomer", _edit110_start)
s = s[:_edit110_start + 1] + r'''Future<void> _editDebt(BuildContext context, AppStore store, Debt debt) async {
  // Fiado com itens edita item por item; fiado antigo de um item só
  // vira um item editável com os mesmos valores, sem perder nada.
  final drafts = debt.items.isNotEmpty
      ? [
          for (final item in debt.items)
            _DebtItemDraft(
              description: item.description,
              quantity: _fmtQuantity(item.quantity),
              unitPrice:
                  item.unitPrice.toStringAsFixed(2).replaceAll('.', ','),
            )
        ]
      : [
          _DebtItemDraft(
            description: debt.description,
            quantity: _fmtQuantity(debt.quantity ?? 1),
            unitPrice: (debt.unitPrice ?? debt.amount)
                .toStringAsFixed(2)
                .replaceAll('.', ','),
          )
        ];
  DateTime? purchaseDate = debt.purchaseDate;
  DateTime due = debt.due;
  String? error;

  DateTime clampDate(DateTime d, DateTime first, DateTime last) =>
      d.isBefore(first) ? first : (d.isAfter(last) ? last : d);

  final ok = await showDialog<bool>(context: context, builder: (ctx) =>
      StatefulBuilder(builder: (ctx, set) => AlertDialog(
        title: const Text('Editar fiado'),
        content: SingleChildScrollView(child: Column(mainAxisSize: MainAxisSize.min, children: [
          _debtItemsEditor(
            drafts: drafts,
            onChanged: () => set(() => error = null),
            onAdd: () => set(() {
              drafts.add(_DebtItemDraft());
              error = null;
            }),
            onRemove: (index) => set(() {
              drafts.removeAt(index).dispose();
              error = null;
            }),
          ),
          if (debt.paid > 0) ...[
            const SizedBox(height: 6),
            Align(alignment: Alignment.centerLeft, child: Text(
              'Já pago neste fiado: ${money.format(debt.paid)}. '
              'O total não pode ficar menor que isso.',
              style: const TextStyle(color: Colors.black54, fontSize: 12))),
          ],
          const SizedBox(height: 10),
          Row(children: [const Text('Data da compra: '), TextButton(onPressed: () async {
            final first = DateTime.now().subtract(const Duration(days: 3650));
            final last = DateTime.now();
            final d = await showDatePicker(context: ctx,
                initialDate: clampDate(purchaseDate ?? last, first, last),
                firstDate: first, lastDate: last);
            if (d != null) set(() => purchaseDate = d);
          }, child: Text(purchaseDate == null ? 'Não informada' : dates.format(purchaseDate!)))]),
          Row(children: [const Text('Vencimento: '), TextButton(onPressed: () async {
            final first = DateTime.now().subtract(const Duration(days: 3650));
            final last = DateTime.now().add(const Duration(days: 3650));
            final d = await showDatePicker(context: ctx,
                initialDate: clampDate(due, first, last),
                firstDate: first, lastDate: last);
            if (d != null) set(() => due = d);
          }, child: Text(dates.format(due)))]),
          if (error != null) ...[
            const SizedBox(height: 8),
            Align(alignment: Alignment.centerLeft, child: Text(error!,
                style: const TextStyle(color: Colors.red, fontSize: 13))),
          ],
        ])),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false),
              child: const Text('Cancelar')),
          FilledButton(onPressed: () {
            final draftsError = _draftsError(drafts);
            final value = _draftsTotal(drafts);
            if (draftsError != null) {
              set(() => error = draftsError);
            } else if (value < debt.paid - 0.005) {
              set(() => error = 'Já foram pagos ${money.format(debt.paid)} neste fiado, '
                  'então o total não pode ser menor que isso.');
            } else {
              Navigator.pop(ctx, true);
            }
          }, child: const Text('Salvar alterações')),
        ],
      )));
  if (ok == true && _draftsError(drafts) == null) {
    final items = _draftsToItems(drafts);
    final value = items.fold(0.0, (sum, item) => sum + item.subtotal);
    if (value > 0) {
      store.updateDebt(debt,
          description: items.map((item) => item.description).join(', '),
          amount: value, due: due, purchaseDate: purchaseDate,
          quantity: items.length == 1 ? items.first.quantity : null,
          unitPrice: items.length == 1 ? items.first.unitPrice : null,
          items: items);
      if (context.mounted) {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(
            content: Text('Fiado atualizado. Total: ${money.format(debt.amount)}.')));
      }
    }
  }
  for (final draft in drafts) {
    draft.dispose();
  }
}
''' + s[_edit110_end:]

# Conferências finais e versão 1.10.0 sincronizada.
for _needle110 in ("Adicionar outro item", "Total da compra",
                   "class DebtItem", "'items': items.map",
                   "Compra registrada", "Mensagem da última compra",
                   "com vencimento em", "Relatório de cobrança",
                   "grátis até 50 clientes"):
    if _needle110 not in s:
        raise SystemExit(f"Melhoria não localizada (1.10.0): {_needle110}")
if "TextEditingController(text: 'Compra')" in s:
    raise SystemExit("Campo de produto ainda vem preenchido (1.10.0).")
for _fn110 in ("String _saleText(", "String _receiptText(",
               "String _customerReceiptText("):
    _start110 = s.index(_fn110)
    _segment110 = s[_start110:s.index("\n}\n", _start110)]
    if _segment110.count("store.shopName") > 2:
        raise SystemExit(f"Nome da empresa duplicado em {_fn110} (1.10.0).")
if "'1.9.3'" not in s:
    raise SystemExit("Rótulo de versão não localizado (1.10.0).")
s = s.replace("'1.9.3'", "'1.10.0'")
_pubspec_110 = Path("pubspec.yaml")
_p110 = _pubspec_110.read_text()
if "version: 1.9.3+31" not in _p110:
    raise SystemExit("Versão do pubspec não localizada (1.10.0).")
_pubspec_110.write_text(_p110.replace("version: 1.9.3+31", "version: 1.10.0+32", 1))

main.write_text(s)
print("Versão 1.10.0: vários itens no Novo fiado somando e salvando "
      "tudo junto, campo de produto vazio e nome da empresa uma vez "
      "só nas mensagens (sem assinatura duplicada).")


# --- 1.11.0: lista de produtos com aba própria + seletor no fiado.
# Pedidos dele em 2026-12-31: na descrição do produto, um "maisinho"
# para selecionar da lista de produtos, e a lista numa aba principal,
# junto de Início, Vendas, Clientes e Gestão. Barra inferior vira
# Início, Vendas, Clientes, Produtos, Gestão (Gestão anda de 3 para 4;
# todos os onNavigate(3) apontavam para a Gestão). Produto tem nome e
# preço; no Novo/Editar fiado, o botão + ao lado da descrição abre o
# seletor e preenche descrição e valor, faltando só a quantidade
# (continua vazia/obrigatória). Digitar avulso continua possível.
# Dados: chave 'products' com as mesmas proteções (saves serializados,
# cópia anterior products_prev, trava anti-apagar, recuperar dados
# anteriores). Backup inclui produtos; backup antigo sem o campo
# restaura sem apagar os produtos atuais, como a chave Pix. Excluir
# produto não altera fiados já lançados (o item guarda nome e valor).
def _rep111(old, new, label):
    global s
    if old not in s:
        print(f"::error::Trecho nao localizado (1.11.0): {label}", flush=True)
        raise SystemExit(f"Trecho não localizado (1.11.0): {label}")
    s = s.replace(old, new, 1)


# Modelo do produto cadastrado.
_rep111(
    "/// Um item de uma compra fiada:",
    "/// Produto cadastrado na aba Produtos: nome e preço de cada um.\n"
    "/// Serve para preencher o item do fiado pelo botão +; o fiado\n"
    "/// guarda nome e valor no próprio item, então excluir ou mudar o\n"
    "/// produto depois não altera fiados já lançados.\n"
    "class Product {\n"
    "  Product({required this.id, required this.name, required this.price});\n"
    "  final String id;\n"
    "  String name;\n"
    "  double price;\n"
    "  Map<String, dynamic> toJson() =>\n"
    "      {'id': id, 'name': name, 'price': price};\n"
    "  factory Product.fromJson(Map<String, dynamic> j) => Product(\n"
    "      id: (j['id'] ?? '').toString(),\n"
    "      name: (j['name'] ?? '').toString(),\n"
    "      price: (j['price'] as num?)?.toDouble() ?? 0);\n"
    "}\n"
    "\n"
    "/// Um item de uma compra fiada:",
    "modelo de produto")

# Lista de produtos na store, carregada com fallback para a cópia.
_rep111(
    "  final List<SaleRecord> sales = [];",
    "  final List<SaleRecord> sales = [];\n"
    "  final List<Product> products = [];\n"
    "\n"
    "  /// Produtos em ordem de nome, para a aba e para o seletor.\n"
    "  List<Product> get sortedProducts => [...products]..sort((a, b) =>\n"
    "      a.name.toLowerCase().compareTo(b.name.toLowerCase()));",
    "lista de produtos na store")
_rep111(
    "    sales.addAll(_decodeStored('sales', SaleRecord.fromJson));",
    "    sales.addAll(_decodeStored('sales', SaleRecord.fromJson));\n"
    "    products.addAll(_decodeStored('products', Product.fromJson)\n"
    "        .where((p) => p.name.trim().isNotEmpty && p.price > 0));",
    "carga de produtos")

# Save serializado cobrindo produtos, com trava anti-apagar própria:
# excluir o último produto usa allowEmptyProducts e não mexe na cópia
# anterior das outras listas.
_rep111(
    "  Future<void> save({bool allowEmpty = false}) {",
    "  Future<void> save(\n"
    "      {bool allowEmpty = false, bool allowEmptyProducts = false}) {",
    "assinatura do save")
_rep111(
    "    final salesJson = jsonEncode(sales.map((x) => x.toJson()).toList());",
    "    final salesJson = jsonEncode(sales.map((x) => x.toJson()).toList());\n"
    "    final productsJson =\n"
    "        jsonEncode(products.map((x) => x.toJson()).toList());",
    "snapshot de produtos no save")
_rep111(
    "    final salesEmpty = sales.isEmpty;",
    "    final salesEmpty = sales.isEmpty;\n"
    "    final productsEmpty = products.isEmpty;",
    "produtos vazios no save")
_rep111(
    "Future<void> writeList(String key, String json, bool isEmpty) async {",
    "Future<void> writeList(String key, String json, bool isEmpty,\n"
    "          {bool allow = false}) async {",
    "trava anti-apagar por lista (assinatura)")
_rep111(
    "if (!allowEmpty && isEmpty && current != null && current != '[]') {",
    "if (!allowEmpty && !allow && isEmpty && current != null && current != '[]') {",
    "trava anti-apagar por lista (condição)")
_rep111(
    "      await writeList('sales', salesJson, salesEmpty);",
    "      await writeList('sales', salesJson, salesEmpty);\n"
    "      await writeList('products', productsJson, productsEmpty,\n"
    "          allow: allowEmptyProducts);",
    "gravação de produtos")

# Recuperar dados anteriores também volta os produtos da cópia. Se a
# cópia nunca existiu (antes da 1.11.0), os produtos atuais ficam.
_rep111(
    "    final prevSales = _decodeStored('sales_prev', SaleRecord.fromJson);",
    "    final prevSales = _decodeStored('sales_prev', SaleRecord.fromJson);\n"
    "    final prevProductsRaw = prefs?.getString('products_prev');\n"
    "    final prevProducts = _decodeStored('products_prev', Product.fromJson)\n"
    "        .where((p) => p.name.trim().isNotEmpty && p.price > 0)\n"
    "        .toList();",
    "cópia anterior de produtos")
_rep111(
    "    if (prevCustomers.isEmpty && prevDebts.isEmpty && prevSales.isEmpty) {",
    "    if (prevCustomers.isEmpty &&\n"
    "        prevDebts.isEmpty &&\n"
    "        prevSales.isEmpty &&\n"
    "        prevProducts.isEmpty) {",
    "sem cópia anterior")
_rep111(
    """    sales
      ..clear()
      ..addAll(prevSales);""",
    """    sales
      ..clear()
      ..addAll(prevSales);
    if (prevProductsRaw != null) {
      products
        ..clear()
        ..addAll(prevProducts);
    }""",
    "recuperar produtos anteriores")

# CRUD de produtos na store.
_rep111(
    "  Debt addDebt(String customerId, String description, double amount, DateTime due,",
    """  Product addProduct(String name, double price) {
    final product = Product(
        id: DateTime.now().microsecondsSinceEpoch.toString(),
        name: name.trim(),
        price: price);
    products.add(product);
    save();
    return product;
  }

  void updateProduct(Product product,
      {required String name, required double price}) {
    product.name = name.trim();
    product.price = price;
    save();
  }

  void deleteProduct(String productId) {
    products.removeWhere((p) => p.id == productId);
    save(allowEmptyProducts: true);
  }

  Debt addDebt(String customerId, String description, double amount, DateTime due,""",
    "CRUD de produtos")

# Backup inclui produtos; backup antigo sem o campo mantém os atuais.
_rep111(
    "  'sales': store.sales.map((v) => v.toJson()).toList(),",
    "  'sales': store.sales.map((v) => v.toJson()).toList(),\n"
    "  'products': store.products.map((p) => p.toJson()).toList(),",
    "produtos no backup")
_rep111(
    "({int customers, int debts, int sales}) _restoreBackup(AppStore store, String content) {",
    "({int customers, int debts, int sales, int products}) _restoreBackup(\n"
    "    AppStore store, String content) {",
    "assinatura da restauração")
_rep111(
    """  final rawSales = decoded['sales'];
  final sales = rawSales is List
      ? rawSales
          .map((x) => SaleRecord.fromJson(Map<String, dynamic>.from(x as Map)))
          .toList()
      : <SaleRecord>[];""",
    """  final rawSales = decoded['sales'];
  final sales = rawSales is List
      ? rawSales
          .map((x) => SaleRecord.fromJson(Map<String, dynamic>.from(x as Map)))
          .toList()
      : <SaleRecord>[];
  // Backup antigo, sem produtos: mantém os produtos atuais do aparelho,
  // igual à regra da chave Pix. Com produtos, substitui a lista.
  final rawProducts = decoded['products'];
  final products = rawProducts is List
      ? rawProducts
          .map((x) => Product.fromJson(Map<String, dynamic>.from(x as Map)))
          .where((p) => p.name.trim().isNotEmpty && p.price > 0)
          .toList()
      : null;""",
    "produtos na restauração")
_rep111(
    """  store.sales
    ..clear()
    ..addAll(sales);""",
    """  store.sales
    ..clear()
    ..addAll(sales);
  if (products != null) {
    store.products
      ..clear()
      ..addAll(products);
  }""",
    "aplicar produtos restaurados")
_rep111(
    "  return (customers: customers.length, debts: debts.length, sales: sales.length);",
    "  return (\n"
    "    customers: customers.length,\n"
    "    debts: debts.length,\n"
    "    sales: sales.length,\n"
    "    products: store.products.length\n"
    "  );",
    "resumo da restauração")
_rep111(
    "int salesCount;",
    "int salesCount;\n  int? productsCount;",
    "contagem de produtos no backup")
_rep111(
    "    salesCount = decoded['sales'] is List ? (decoded['sales'] as List).length : 0;",
    "    salesCount = decoded['sales'] is List ? (decoded['sales'] as List).length : 0;\n"
    "    productsCount =\n"
    "        decoded['products'] is List ? (decoded['products'] as List).length : null;",
    "contar produtos do backup")
_rep111(
    r"""    content: Text('O backup tem $customersCount cliente(s), $debtsCount fiado(s) e $salesCount venda(s).\n\n'""",
    r"""    content: Text('O backup tem $customersCount cliente(s), $debtsCount fiado(s), $salesCount venda(s)'
        '${productsCount == null ? ' e não traz produtos (os atuais ficam)' : ' e $productsCount produto(s)'}.\n\n'""",
    "confirmação de restauração com produtos")
_rep111(
    """      content: Text('Backup restaurado: ${summary.customers} cliente(s), ${summary.debts} fiado(s) e ${summary.sales} venda(s).')));""",
    """      content: Text('Backup restaurado: ${summary.customers} cliente(s), ${summary.debts} fiado(s), ${summary.sales} venda(s) e ${summary.products} produto(s).')));""",
    "aviso de backup restaurado com produtos")

# Aba Produtos na barra inferior, entre Clientes e Gestão.
_rep111(
    "ToolsPage(store: widget.store),",
    "ProductsPage(store: widget.store),\n        ToolsPage(store: widget.store),",
    "página de produtos")
_rep111(
    "NavigationDestination(icon: Icon(Icons.calculate_outlined), selectedIcon: Icon(Icons.calculate), label: 'Gestão'),",
    "NavigationDestination(icon: Icon(Icons.inventory_2_outlined), selectedIcon: Icon(Icons.inventory_2), label: 'Produtos'),\n            NavigationDestination(icon: Icon(Icons.calculate_outlined), selectedIcon: Icon(Icons.calculate), label: 'Gestão'),",
    "aba Produtos na barra")
# Gestão andou de 3 para 4: atalho Configurações e aviso de backup.
_nav111_count = s.count("onNavigate(3)")
if _nav111_count == 0:
    print("::error::Atalhos para a Gestão não localizados (1.11.0).", flush=True)
    raise SystemExit("Atalhos para a Gestão não localizados (1.11.0).")
s = s.replace("onNavigate(3)", "onNavigate(4)")

# Tela de produtos, cadastro/edição e seletor, antes dos rascunhos de
# item do fiado.
_rep111(
    "/// Rascunho de um item nos diálogos de fiado (Novo/Editar).",
    r'''/// Cadastro/edição de produto: nome e preço obrigatórios, preço
/// maior que zero, erro visível mantendo o digitado. Devolve o
/// produto salvo, ou null se cancelar.
Future<Product?> _productDialog(BuildContext context, AppStore store,
    {Product? existing}) async {
  final name = TextEditingController(text: existing?.name ?? '');
  final price = TextEditingController(
      text: existing == null
          ? ''
          : existing.price.toStringAsFixed(2).replaceAll('.', ','));
  String? error;
  final result = await showDialog<Product>(
    context: context,
    builder: (ctx) => StatefulBuilder(
      builder: (ctx, setDialogState) => AlertDialog(
        title: Text(existing == null ? 'Novo produto' : 'Editar produto'),
        content: Column(mainAxisSize: MainAxisSize.min, children: [
          TextField(
            controller: name,
            textCapitalization: TextCapitalization.sentences,
            autofocus: existing == null,
            onChanged: (_) => setDialogState(() => error = null),
            decoration: const InputDecoration(
                labelText: 'Nome do produto', hintText: 'Ex.: sabonete'),
          ),
          const SizedBox(height: 12),
          TextField(
            controller: price,
            onTap: () => price.selection = TextSelection(
                baseOffset: 0, extentOffset: price.text.length),
            keyboardType:
                const TextInputType.numberWithOptions(decimal: true),
            onChanged: (_) => setDialogState(() => error = null),
            decoration: const InputDecoration(
                labelText: 'Preço de cada um (R\$)',
                hintText: 'Ex.: 14,00',
                prefixText: 'R\$ '),
          ),
          if (error != null) ...[
            const SizedBox(height: 10),
            Align(
              alignment: Alignment.centerLeft,
              child: Text(error!,
                  style: const TextStyle(
                      color: Colors.red, fontWeight: FontWeight.w600)),
            ),
          ],
        ]),
        actions: [
          TextButton(
              onPressed: () => Navigator.pop(ctx),
              child: const Text('Cancelar')),
          FilledButton(
            onPressed: () {
              final productName = name.text.trim();
              final parsed = _parseMoneyInput(price.text);
              if (productName.isEmpty) {
                setDialogState(
                    () => error = 'Informe o nome do produto.');
                return;
              }
              if (parsed == null || parsed <= 0) {
                setDialogState(() => error =
                    'Informe o preço, maior que zero, por exemplo 14,00.');
                return;
              }
              final Product saved;
              if (existing == null) {
                saved = store.addProduct(productName, parsed);
              } else {
                store.updateProduct(existing,
                    name: productName, price: parsed);
                saved = existing;
              }
              Navigator.pop(ctx, saved);
            },
            child: const Text('Salvar produto'),
          ),
        ],
      ),
    ),
  );
  // Espera a animação de saída do diálogo para descartar os campos.
  Future<void>.delayed(const Duration(milliseconds: 300), () {
    name.dispose();
    price.dispose();
  });
  return result;
}

/// Seletor de produto do botão + no item do fiado: busca + lista com
/// nome e preço. Lista vazia (ou busca sem resultado) oferece
/// cadastrar ali mesmo, sem perder os itens já digitados no diálogo
/// do fiado, e já devolve o produto recém-cadastrado escolhido.
Future<Product?> _pickProduct(BuildContext context, AppStore store) async {
  final search = TextEditingController();
  final result = await showDialog<Product>(
    context: context,
    builder: (ctx) => StatefulBuilder(
      builder: (ctx, setDialogState) {
        final query = search.text.trim().toLowerCase();
        final visible = store.sortedProducts
            .where((p) =>
                query.isEmpty || p.name.toLowerCase().contains(query))
            .toList();
        return AlertDialog(
          title: const Text('Escolher produto'),
          content: SizedBox(
            width: double.maxFinite,
            child: Column(mainAxisSize: MainAxisSize.min, children: [
              TextField(
                controller: search,
                onChanged: (_) => setDialogState(() {}),
                decoration: const InputDecoration(
                  hintText: 'Buscar produto',
                  prefixIcon: Icon(Icons.search),
                ),
              ),
              const SizedBox(height: 8),
              if (visible.isEmpty)
                Padding(
                  padding: const EdgeInsets.symmetric(vertical: 16),
                  child: Text(
                    store.products.isEmpty
                        ? 'Nenhum produto cadastrado ainda. '
                            'Cadastre o primeiro e ele já entra no item.'
                        : 'Nenhum produto com esse nome na lista.',
                    textAlign: TextAlign.center,
                    style: const TextStyle(color: _muted),
                  ),
                )
              else
                SizedBox(
                  height: 320,
                  child: ListView.builder(
                    shrinkWrap: true,
                    itemCount: visible.length,
                    itemBuilder: (_, i) {
                      final product = visible[i];
                      return ListTile(
                        contentPadding: EdgeInsets.zero,
                        leading: _softIconCircle(
                            Icons.inventory_2_outlined, _brandGreen,
                            radius: 19),
                        title: Text(product.name,
                            maxLines: 1,
                            overflow: TextOverflow.ellipsis),
                        trailing: Text(money.format(product.price),
                            maxLines: 1,
                            softWrap: false,
                            style: const TextStyle(
                                fontWeight: FontWeight.w800,
                                color: _brandDark)),
                        onTap: () => Navigator.pop(ctx, product),
                      );
                    },
                  ),
                ),
            ]),
          ),
          actions: [
            TextButton(
                onPressed: () => Navigator.pop(ctx),
                child: const Text('Cancelar')),
            FilledButton.icon(
              onPressed: () async {
                final created = await _productDialog(ctx, store);
                if (created != null && ctx.mounted) {
                  Navigator.pop(ctx, created);
                }
              },
              icon: const Icon(Icons.add),
              label: const Text('Novo produto'),
            ),
          ],
        );
      },
    ),
  );
  Future<void>.delayed(
      const Duration(milliseconds: 300), search.dispose);
  return result;
}

/// Aba Produtos: lista cadastrada com nome e preço, busca, novo
/// produto visível, editar e excluir com confirmação.
class ProductsPage extends StatefulWidget {
  const ProductsPage({super.key, required this.store});
  final AppStore store;
  @override
  State<ProductsPage> createState() => _ProductsPageState();
}

class _ProductsPageState extends State<ProductsPage> {
  final _search = TextEditingController();

  @override
  void dispose() {
    _search.dispose();
    super.dispose();
  }

  Future<void> _confirmDelete(Product product) async {
    final store = widget.store;
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Excluir produto?'),
        content: Text(
            'Excluir "${product.name}" da lista de produtos? '
            'Os fiados já lançados com ele não mudam.'),
        actions: [
          TextButton(
              onPressed: () => Navigator.pop(ctx, false),
              child: const Text('Cancelar')),
          FilledButton(
            onPressed: () => Navigator.pop(ctx, true),
            child: const Text('Excluir'),
          ),
        ],
      ),
    );
    if (ok == true) {
      store.deleteProduct(product.id);
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
            SnackBar(content: Text('Produto "${product.name}" excluído.')));
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final store = widget.store;
    final query = _search.text.trim().toLowerCase();
    final visible = store.sortedProducts
        .where((p) => query.isEmpty || p.name.toLowerCase().contains(query))
        .toList();
    return Column(children: [
      Padding(
        padding: const EdgeInsets.fromLTRB(12, 12, 12, 4),
        child: Row(children: [
          Expanded(
            child: TextField(
              controller: _search,
              onChanged: (_) => setState(() {}),
              decoration: InputDecoration(
                hintText: 'Buscar produto',
                prefixIcon: const Icon(Icons.search),
                filled: true,
                fillColor: Colors.white,
                border: OutlineInputBorder(
                    borderRadius: BorderRadius.circular(12)),
              ),
            ),
          ),
          const SizedBox(width: 8),
          FilledButton.icon(
            onPressed: () => _productDialog(context, store),
            icon: const Icon(Icons.add),
            label: const Text('Novo produto'),
          ),
        ]),
      ),
      Padding(
        padding: const EdgeInsets.fromLTRB(16, 4, 16, 4),
        child: Align(
          alignment: Alignment.centerLeft,
          child: Text(
            store.products.isEmpty
                ? 'Cadastre os produtos que você mais vende fiado. '
                    'Depois, no Novo fiado, toque no + ao lado da '
                    'descrição para escolher da lista.'
                : '${store.products.length} '
                    '${store.products.length == 1 ? 'produto cadastrado' : 'produtos cadastrados'} • '
                    'no fiado, toque no + para escolher',
            style: const TextStyle(fontSize: 12.5, color: _muted),
          ),
        ),
      ),
      Expanded(
        child: visible.isEmpty
            ? Center(
                child: _emptyState(
                Icons.inventory_2_outlined,
                store.products.isEmpty
                    ? 'Nenhum produto cadastrado'
                    : 'Nenhum produto nessa busca',
                store.products.isEmpty
                    ? 'Toque em Novo produto e cadastre o primeiro, '
                        'com nome e preço.'
                    : 'Confira o nome ou cadastre um produto novo.'))
            : ListView.builder(
                padding: const EdgeInsets.all(12),
                itemCount: visible.length,
                itemBuilder: (_, i) {
                  final product = visible[i];
                  return Card(
                    color: Colors.white,
                    child: ListTile(
                      leading: _softIconCircle(
                          Icons.inventory_2_outlined, _brandGreen,
                          radius: 20),
                      title: Text(product.name,
                          maxLines: 1, overflow: TextOverflow.ellipsis),
                      subtitle: Text(
                          'Preço de cada um: ${money.format(product.price)}'),
                      trailing: Row(mainAxisSize: MainAxisSize.min, children: [
                        IconButton(
                          tooltip: 'Editar ${product.name}',
                          onPressed: () => _productDialog(context, store,
                              existing: product),
                          icon: const Icon(Icons.edit_outlined),
                        ),
                        IconButton(
                          tooltip: 'Excluir ${product.name}',
                          onPressed: () => _confirmDelete(product),
                          icon: const Icon(Icons.delete_outline,
                              color: Colors.red),
                        ),
                      ]),
                      onTap: () => _productDialog(context, store,
                          existing: product),
                    ),
                  );
                },
              ),
      ),
    ]);
  }
}

/// Rascunho de um item nos diálogos de fiado (Novo/Editar).''',
    "aba Produtos, cadastro e seletor")

# Botão + em cada item do Novo/Editar fiado, ao lado da descrição.
_rep111(
    """Widget _debtItemsEditor({
  required List<_DebtItemDraft> drafts,""",
    """Widget _debtItemsEditor({
  required BuildContext context,
  required AppStore store,
  required List<_DebtItemDraft> drafts,""",
    "editor de itens recebe contexto e store")
_rep111(
    """      _debtItemsEditor(
        drafts: drafts,""",
    """      _debtItemsEditor(
        context: ctx,
        store: store,
        drafts: drafts,""",
    "seletor no Novo fiado")
_rep111(
    """          _debtItemsEditor(
            drafts: drafts,""",
    """          _debtItemsEditor(
            context: ctx,
            store: store,
            drafts: drafts,""",
    "seletor no Editar fiado")
_rep111(
    """          TextField(
            controller: drafts[i].description,
            textCapitalization: TextCapitalization.sentences,
            onChanged: (_) => onChanged(),
            decoration: const InputDecoration(
                labelText: 'Produto / descrição',
                hintText: 'Ex.: sabonete'),
          ),""",
    """          Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Expanded(
              child: TextField(
                controller: drafts[i].description,
                textCapitalization: TextCapitalization.sentences,
                onChanged: (_) => onChanged(),
                decoration: const InputDecoration(
                    labelText: 'Produto / descrição',
                    hintText: 'Ex.: sabonete'),
              ),
            ),
            const SizedBox(width: 8),
            IconButton.filled(
              tooltip: 'Escolher da lista de produtos',
              onPressed: () async {
                final product = await _pickProduct(context, store);
                if (product == null) return;
                drafts[i].description.text = product.name;
                drafts[i].unitPrice.text =
                    product.price.toStringAsFixed(2).replaceAll('.', ',');
                onChanged();
              },
              icon: const Icon(Icons.add),
            ),
          ]),""",
    "botão + da lista de produtos")

# Conferências finais e versão 1.11.0 sincronizada.
for _needle111 in ("label: 'Produtos'", "Novo produto", "Escolher produto",
                   "Escolher da lista de produtos", "ProductsPage",
                   "class Product", "'products': store.products",
                   "Adicionar outro item", "Total da compra",
                   "grátis até 50 clientes"):
    if _needle111 not in s:
        print(f"::error::Melhoria nao localizada (1.11.0): {_needle111}", flush=True)
        raise SystemExit(f"Melhoria não localizada (1.11.0): {_needle111}")
if "onNavigate(3)" in s:
    print("::error::Atalho ainda aponta para a aba antiga (1.11.0).", flush=True)
    raise SystemExit("Atalho ainda aponta para a aba antiga (1.11.0).")
if s.count("label: 'Produtos'") != 1:
    print("::error::Aba Produtos duplicada ou ausente (1.11.0).", flush=True)
    raise SystemExit("Aba Produtos duplicada ou ausente (1.11.0).")
if "'1.10.0'" not in s:
    print("::error::Rótulo de versão não localizado (1.11.0).", flush=True)
    raise SystemExit("Rótulo de versão não localizado (1.11.0).")
s = s.replace("'1.10.0'", "'1.11.0'")
_pubspec_1110 = Path("pubspec.yaml")
_p1110 = _pubspec_1110.read_text()
if "version: 1.10.0+32" not in _p1110:
    print("::error::Versão do pubspec não localizada (1.11.0).", flush=True)
    raise SystemExit("Versão do pubspec não localizada (1.11.0).")
_pubspec_1110.write_text(
    _p1110.replace("version: 1.10.0+32", "version: 1.11.0+33", 1))

main.write_text(s)
print("Versão 1.11.0: aba Produtos na barra inferior (Início, Vendas, "
      "Clientes, Produtos, Gestão), cadastro de produtos com nome e "
      "preço e botão + no item do fiado para escolher da lista, "
      "preenchendo descrição e valor e faltando só a quantidade.")


# --- 1.11.1: seletor de produtos visível e relendo a lista salva.
# Relato dele em 2026-12-31 com print da 1.11.0: na tela Novo fiado,
# com o campo de descrição focado e o teclado aberto, a lista de
# produtos cadastrados não abria/aparecia. O + era só um ícone sem
# rótulo e o seletor era um diálogo estreito disputando espaço com o
# teclado; nada relia os produtos salvos ao abrir. Correção: botão
# rotulado "+ Escolher produto da lista" em cada item, fecha o teclado
# antes, relê os produtos do armazenamento, e abre a lista em folha
# grande (bottom sheet) com produto e valor, busca e Novo produto.
# Também espaça o título "Item N" do rótulo flutuante do campo.
def _rep1111(old, new, label):
    global s
    if old not in s:
        print(f"::error::Trecho nao localizado (1.11.1): {label}", flush=True)
        raise SystemExit(f"Trecho não localizado (1.11.1): {label}")
    s = s.replace(old, new, 1)


# Reler produtos salvos antes de abrir o seletor: a lista mostrada é
# sempre a cadastrada na aba Produtos, mesmo se o estado em memória
# estiver atrasado.
_rep1111(
    "  List<Product> get sortedProducts => [...products]..sort((a, b) =>\n"
    "      a.name.toLowerCase().compareTo(b.name.toLowerCase()));",
    "  List<Product> get sortedProducts => [...products]..sort((a, b) =>\n"
    "      a.name.toLowerCase().compareTo(b.name.toLowerCase()));\n"
    "\n"
    "  /// Relê os produtos salvos no aparelho e atualiza a lista em\n"
    "  /// memória. Usado ao abrir o seletor do fiado e a aba Produtos,\n"
    "  /// para a lista ser sempre a cadastrada, sem reabrir o app.\n"
    "  void refreshProducts() {\n"
    "    if (prefs == null) return;\n"
    "    final stored = _decodeStored('products', Product.fromJson)\n"
    "        .where((p) => p.name.trim().isNotEmpty && p.price > 0)\n"
    "        .toList();\n"
    "    final same = stored.length == products.length &&\n"
    "        stored.every((p) => products.any((x) =>\n"
    "            x.id == p.id && x.name == p.name && x.price == p.price));\n"
    "    if (same) return;\n"
    "    // Só substitui se o salvo tiver produtos ou a memória estiver\n"
    "    // vazia: nunca apaga a lista em memória por leitura vazia.\n"
    "    if (stored.isEmpty && products.isNotEmpty) return;\n"
    "    products\n"
    "      ..clear()\n"
    "      ..addAll(stored);\n"
    "    notifyListeners();\n"
    "  }",
    "relê produtos salvos")

# Seletor em folha grande, relendo a lista e ouvindo a store.
_old_pick_start = s.index("Future<Product?> _pickProduct")
_old_pick_end = s.index("/// Aba Produtos:")
_new_pick = r'''Future<Product?> _pickProduct(BuildContext context, AppStore store) async {
  // Fecha o teclado do campo de descrição e relê a lista cadastrada:
  // a folha abre grande, por cima, com produto e valor de cada um.
  FocusScope.of(context).unfocus();
  store.refreshProducts();
  final search = TextEditingController();
  final result = await showModalBottomSheet<Product>(
    context: context,
    isScrollControlled: true,
    useSafeArea: true,
    showDragHandle: true,
    builder: (ctx) => StatefulBuilder(
      builder: (ctx, setSheetState) {
        return AnimatedBuilder(
          animation: store,
          builder: (ctx, _) {
            final query = search.text.trim().toLowerCase();
            final visible = store.sortedProducts
                .where((p) =>
                    query.isEmpty || p.name.toLowerCase().contains(query))
                .toList();
            return Padding(
              padding: EdgeInsets.only(
                  left: 16,
                  right: 16,
                  bottom: MediaQuery.of(ctx).viewInsets.bottom + 16),
              child: SizedBox(
                height: MediaQuery.of(ctx).size.height * 0.72,
                child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      const Text('Escolher produto da lista',
                          style: TextStyle(
                              fontSize: 19, fontWeight: FontWeight.w800)),
                      const SizedBox(height: 4),
                      Text(
                        store.products.isEmpty
                            ? 'Nenhum produto cadastrado ainda.'
                            : '${store.products.length} '
                                '${store.products.length == 1 ? 'produto cadastrado' : 'produtos cadastrados'}'
                                ' • toque para preencher nome e valor',
                        style: const TextStyle(fontSize: 12.5, color: _muted),
                      ),
                      const SizedBox(height: 10),
                      TextField(
                        controller: search,
                        onChanged: (_) => setSheetState(() {}),
                        decoration: const InputDecoration(
                          hintText: 'Buscar produto',
                          prefixIcon: Icon(Icons.search),
                        ),
                      ),
                      const SizedBox(height: 8),
                      Expanded(
                        child: visible.isEmpty
                            ? Center(
                                child: Text(
                                  store.products.isEmpty
                                      ? 'Cadastre o primeiro produto e ele '
                                          'já entra no item, com o valor.'
                                      : 'Nenhum produto com esse nome '
                                          'na lista.',
                                  textAlign: TextAlign.center,
                                  style: const TextStyle(color: _muted),
                                ),
                              )
                            : ListView.separated(
                                itemCount: visible.length,
                                separatorBuilder: (_, __) =>
                                    const Divider(height: 1),
                                itemBuilder: (_, i) {
                                  final product = visible[i];
                                  return ListTile(
                                    contentPadding: EdgeInsets.zero,
                                    leading: _softIconCircle(
                                        Icons.inventory_2_outlined,
                                        _brandGreen,
                                        radius: 19),
                                    title: Text(product.name,
                                        maxLines: 1,
                                        overflow: TextOverflow.ellipsis,
                                        style: const TextStyle(
                                            fontWeight: FontWeight.w700)),
                                    subtitle: const Text(
                                        'Toque para usar este produto'),
                                    trailing: Text(
                                        money.format(product.price),
                                        maxLines: 1,
                                        softWrap: false,
                                        style: const TextStyle(
                                            fontSize: 15,
                                            fontWeight: FontWeight.w800,
                                            color: _brandDark)),
                                    onTap: () =>
                                        Navigator.pop(ctx, product),
                                  );
                                },
                              ),
                      ),
                      const SizedBox(height: 8),
                      Row(children: [
                        Expanded(
                          child: OutlinedButton(
                            onPressed: () => Navigator.pop(ctx),
                            child: const Text('Cancelar'),
                          ),
                        ),
                        const SizedBox(width: 10),
                        Expanded(
                          child: FilledButton.icon(
                            onPressed: () async {
                              final created =
                                  await _productDialog(ctx, store);
                              if (created != null && ctx.mounted) {
                                Navigator.pop(ctx, created);
                              }
                            },
                            icon: const Icon(Icons.add),
                            label: const Text('Novo produto'),
                          ),
                        ),
                      ]),
                    ]),
              ),
            );
          },
        );
      },
    ),
  );
  Future<void>.delayed(
      const Duration(milliseconds: 300), search.dispose);
  return result;
}

'''
s = s[:_old_pick_start] + _new_pick + s[_old_pick_end:]

# Aba Produtos relê a lista ao abrir e atualiza após cadastrar,
# editar ou excluir, sem depender de reabrir o app.
_rep1111(
    "class _ProductsPageState extends State<ProductsPage> {\n"
    "  final _search = TextEditingController();",
    "class _ProductsPageState extends State<ProductsPage> {\n"
    "  final _search = TextEditingController();\n"
    "\n"
    "  @override\n"
    "  void initState() {\n"
    "    super.initState();\n"
    "    widget.store.refreshProducts();\n"
    "  }",
    "aba Produtos relê a lista")
s = s.replace(
    "onPressed: () => _productDialog(context, store),",
    "onPressed: () async {\n"
    "              await _productDialog(context, store);\n"
    "              if (mounted) setState(() {});\n"
    "            },", 1)
s = s.replace(
    "onPressed: () => _productDialog(context, store,\n"
    "                              existing: product),",
    "onPressed: () async {\n"
    "                          await _productDialog(context, store,\n"
    "                              existing: product);\n"
    "                          if (mounted) setState(() {});\n"
    "                        },", 1)
s = s.replace(
    "onTap: () => _productDialog(context, store,\n"
    "                          existing: product),",
    "onTap: () async {\n"
    "                        await _productDialog(context, store,\n"
    "                            existing: product);\n"
    "                        if (mounted) setState(() {});\n"
    "                      },", 1)
_rep1111(
    "    if (ok == true) {\n"
    "      store.deleteProduct(product.id);",
    "    if (ok == true) {\n"
    "      store.deleteProduct(product.id);\n"
    "      if (mounted) setState(() {});",
    "excluir produto atualiza a aba")

# Botão rotulado em cada item, no lugar do + sozinho, e espaçamento
# do título do item para o rótulo flutuante não sobrepor.
_rep1111(
    "          Row(children: [\n"
    "            Expanded(\n"
    "              child: Text('Item ${i + 1}',",
    "          Row(children: [\n"
    "            Expanded(\n"
    "              child: Padding(\n"
    "                padding: const EdgeInsets.only(bottom: 10),\n"
    "                child: Text('Item ${i + 1}',",
    "espaço do título do item (abre)")
_rep1111(
    "                      fontSize: 13.5, fontWeight: FontWeight.w800)),\n"
    "            ),",
    "                      fontSize: 13.5, fontWeight: FontWeight.w800)),\n"
    "              ),\n"
    "            ),",
    "espaço do título do item (fecha)")
_old_plus = """          Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Expanded(
              child: TextField(
                controller: drafts[i].description,
                textCapitalization: TextCapitalization.sentences,
                onChanged: (_) => onChanged(),
                decoration: const InputDecoration(
                    labelText: 'Produto / descrição',
                    hintText: 'Ex.: sabonete'),
              ),
            ),
            const SizedBox(width: 8),
            IconButton.filled(
              tooltip: 'Escolher da lista de produtos',
              onPressed: () async {
                final product = await _pickProduct(context, store);
                if (product == null) return;
                drafts[i].description.text = product.name;
                drafts[i].unitPrice.text =
                    product.price.toStringAsFixed(2).replaceAll('.', ',');
                onChanged();
              },
              icon: const Icon(Icons.add),
            ),
          ]),"""
_new_plus = """          TextField(
            controller: drafts[i].description,
            textCapitalization: TextCapitalization.sentences,
            onChanged: (_) => onChanged(),
            decoration: const InputDecoration(
                labelText: 'Produto / descrição',
                hintText: 'Ex.: sabonete'),
          ),
          const SizedBox(height: 8),
          Align(
            alignment: Alignment.centerLeft,
            child: FilledButton.icon(
              onPressed: () async {
                final product = await _pickProduct(context, store);
                if (product == null) return;
                drafts[i].description.text = product.name;
                drafts[i].unitPrice.text =
                    product.price.toStringAsFixed(2).replaceAll('.', ',');
                onChanged();
              },
              icon: const Icon(Icons.add),
              label: const Text('Escolher produto da lista'),
            ),
          ),"""
_rep1111(_old_plus, _new_plus, "botão rotulado da lista de produtos")

for _needle1111 in ("Escolher produto da lista", "refreshProducts",
                    "showModalBottomSheet<Product>",
                    "toque para preencher nome e valor",
                    "Adicionar outro item", "Total da compra",
                    "grátis até 50 clientes"):
    if _needle1111 not in s:
        print(f"::error::Correcao nao localizada (1.11.1): {_needle1111}",
              flush=True)
        raise SystemExit(f"Correção não localizada (1.11.1): {_needle1111}")
if "IconButton.filled(\n              tooltip: 'Escolher da lista de produtos'" in s:
    print("::error::Botao + antigo ainda presente (1.11.1).", flush=True)
    raise SystemExit("Botão + antigo ainda presente (1.11.1).")
if "'1.11.0'" not in s:
    print("::error::Rótulo de versão não localizado (1.11.1).", flush=True)
    raise SystemExit("Rótulo de versão não localizado (1.11.1).")
s = s.replace("'1.11.0'", "'1.11.1'")
_pubspec_1111 = Path("pubspec.yaml")
_p1111 = _pubspec_1111.read_text()
if "version: 1.11.0+33" not in _p1111:
    print("::error::Versão do pubspec não localizada (1.11.1).", flush=True)
    raise SystemExit("Versão do pubspec não localizada (1.11.1).")
_pubspec_1111.write_text(
    _p1111.replace("version: 1.11.0+33", "version: 1.11.1+34", 1))

main.write_text(s)
print("Versão 1.11.1: seletor de produtos corrigido no Novo/Editar "
      "fiado (botão rotulado, fecha o teclado, relê a lista cadastrada "
      "e abre folha grande com produto e valor) e título do item sem "
      "sobreposição.")


# --- 1.12.0: filtro de período no relatório de vendas.
# Relato dele em 2026-12-31 com print da aba Vendas: o relatório
# trazia só o dia, não o acumulado de todo o período; a pessoa tem
# que filtrar qual período, dia, mês ou todo o período quer ver.
# O filtro Dia/Semana/Mês já existia na tela, mas sem Todo o período
# nem Personalizado e sem ficar claro que o relatório segue o filtro.
# Agora: botões Hoje, Semana, Mês, Todo o período e Personalizado
# (data inicial e final), relatório acumulado do período escolhido
# com quantidade de vendas, quebra por forma de pagamento e lista
# agrupada por dia reconciliando com o total. Vendas de hoje no topo
# continuam como estavam. Sem mudança de dados/formato.
_sales_start1120 = s.index("class _SalesPageState")
_sales1120 = s[_sales_start1120:]


def _rep1120(old, new, label):
    global _sales1120
    if old not in _sales1120:
        print(f"::error::Trecho nao localizado (1.12.0): {label}",
              flush=True)
        raise SystemExit(f"Trecho não localizado (1.12.0): {label}")
    _sales1120 = _sales1120.replace(old, new, 1)


_rep1120(
    "  String _period = 'dia';\n"
    "  DateTime _anchor = _dateOnly(DateTime.now());",
    "  String _period = 'dia';\n"
    "  DateTime _anchor = _dateOnly(DateTime.now());\n"
    "  DateTime _customStart =\n"
    "      DateTime(DateTime.now().year, DateTime.now().month, 1);\n"
    "  DateTime _customEnd = _dateOnly(DateTime.now());\n"
    "  String? _customError;",
    "campos do período personalizado")

_rep1120(
    """      case 'mes':
        return (
          start: DateTime(a.year, a.month, 1),
          end: DateTime(a.year, a.month + 1, 1),
        );
      default:""",
    """      case 'mes':
        return (
          start: DateTime(a.year, a.month, 1),
          end: DateTime(a.year, a.month + 1, 1),
        );
      case 'tudo':
        return (start: DateTime(2000), end: DateTime(2100));
      case 'personalizado':
        final start = _dateOnly(_customStart);
        final end = _dateOnly(_customEnd);
        // Intervalo inválido não soma nada; o erro fica visível na
        // tela e o relatório não abre até corrigir as datas.
        if (end.isBefore(start)) return (start: start, end: start);
        return (start: start, end: end.add(const Duration(days: 1)));
      default:""",
    "intervalos todo o período e personalizado")

_rep1120(
    """  String get _periodLabel {
    final range = _range;
    switch (_period) {
      case 'semana':
        final sunday = range.end.subtract(const Duration(days: 1));
        return '${dates.format(range.start)} a ${dates.format(sunday)}';
      case 'mes':
        final month = _monthNames[range.start.month - 1];
        return '${month[0].toUpperCase()}${month.substring(1)} de ${range.start.year}';
      default:
        return _saleDayLabel(range.start);
    }
  }""",
    """  String get _periodLabel {
    final range = _range;
    switch (_period) {
      case 'semana':
        final sunday = range.end.subtract(const Duration(days: 1));
        return 'Semana • ${dates.format(range.start)} a '
            '${dates.format(sunday)}';
      case 'mes':
        final month = _monthNames[range.start.month - 1];
        return 'Mês • $month/${range.start.year}';
      case 'tudo':
        return 'Todo o período';
      case 'personalizado':
        return '${dates.format(_dateOnly(_customStart))} a '
            '${dates.format(_dateOnly(_customEnd))}';
      default:
        return _saleDayLabel(range.start);
    }
  }""",
    "rótulo do período por extenso")

_rep1120(
    """  bool get _isCurrentPeriod {
    final today = _dateOnly(DateTime.now());""",
    """  bool get _isCurrentPeriod {
    if (_period == 'tudo' || _period == 'personalizado') return true;
    final today = _dateOnly(DateTime.now());""",
    "sem voltar para hoje no todo/personalizado")

_rep1120(
    """  void _move(int direction) {
    setState(() {""",
    """  void _move(int direction) {
    if (_period == 'tudo' || _period == 'personalizado') return;
    setState(() {""",
    "navegação só em dia, semana e mês")

# Relatório acumulado: quantidade de vendas logo após o período;
# quebra por forma, dias agrupados e total já existiam e reconciliam.
_rep1120(
    """      ..writeln('Período: $_periodLabel')
      ..writeln('------------------------------');""",
    """      ..writeln('Período: $_periodLabel')
      ..writeln(sales.length == 1
          ? 'Quantidade de vendas: 1 venda'
          : 'Quantidade de vendas: ${sales.length} vendas')
      ..writeln('------------------------------');""",
    "quantidade de vendas no relatório")

# Botão Relatório não abre com personalizado inválido; o erro fica
# visível na tela, mantendo as datas escolhidas.
_rep1120(
    """                child: OutlinedButton.icon(
                  onPressed: () => _shareTextDialog(context,
                      'Relatório de vendas', _reportText(periodSales, byDay)),""",
    """                child: OutlinedButton.icon(
                  onPressed: () {
                    if (_period == 'personalizado' &&
                        _dateOnly(_customEnd)
                            .isBefore(_dateOnly(_customStart))) {
                      setState(() => _customError =
                          'A data final não pode ser menor que a data '
                          'inicial. Corrija as datas do período '
                          'personalizado.');
                      return;
                    }
                    _shareTextDialog(context, 'Relatório de vendas',
                        _reportText(periodSales, byDay));
                  },""",
    "relatório bloqueado com datas inválidas")

# Filtro visível e completo no lugar do segmentado Dia/Semana/Mês.
_old_filter1120 = """            const SizedBox(height: 18),
            SegmentedButton<String>(
              segments: const [
                ButtonSegment(value: 'dia', label: Text('Dia')),
                ButtonSegment(value: 'semana', label: Text('Semana')),
                ButtonSegment(value: 'mes', label: Text('Mês')),
              ],
              selected: {_period},
              onSelectionChanged: (selected) =>
                  setState(() => _period = selected.first),
            ),
            const SizedBox(height: 6),
            Row(children: [
              IconButton(
                tooltip: 'Período anterior',
                icon: const Icon(Icons.chevron_left),
                onPressed: () => _move(-1),
              ),
              Expanded(
                child: Text(_periodLabel,
                    textAlign: TextAlign.center,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(
                        fontSize: 14.5, fontWeight: FontWeight.bold)),
              ),
              IconButton(
                tooltip: 'Próximo período',
                icon: const Icon(Icons.chevron_right),
                onPressed: () => _move(1),
              ),
            ]),
            if (!_isCurrentPeriod)
              Align(
                child: TextButton(
                  onPressed: () =>
                      setState(() => _anchor = _dateOnly(DateTime.now())),
                  child: const Text('Voltar para hoje'),
                ),
              ),"""
_new_filter1120 = """            const SizedBox(height: 18),
            const Align(
              alignment: Alignment.centerLeft,
              child: Text('Período do relatório',
                  style: TextStyle(
                      fontSize: 14.5, fontWeight: FontWeight.w800)),
            ),
            const SizedBox(height: 8),
            Align(
              alignment: Alignment.centerLeft,
              child: Wrap(spacing: 8, runSpacing: 8, children: [
                for (final option in const [
                  ('dia', 'Hoje'),
                  ('semana', 'Semana'),
                  ('mes', 'Mês'),
                  ('tudo', 'Todo o período'),
                  ('personalizado', 'Personalizado'),
                ])
                  ChoiceChip(
                    label: Text(option.$2),
                    selected: _period == option.$1,
                    onSelected: (_) => setState(() {
                      _period = option.$1;
                      if (option.$1 == 'dia') {
                        _anchor = _dateOnly(DateTime.now());
                      }
                    }),
                  ),
              ]),
            ),
            if (_period == 'personalizado') ...[
              const SizedBox(height: 10),
              Row(children: [
                const Text('De '),
                OutlinedButton(
                  onPressed: () async {
                    final picked = await showDatePicker(
                      context: context,
                      initialDate: _customStart,
                      firstDate:
                          DateTime.now().subtract(const Duration(days: 3650)),
                      lastDate:
                          DateTime.now().add(const Duration(days: 365)),
                    );
                    if (picked == null) return;
                    setState(() {
                      _customStart = _dateOnly(picked);
                      _customError =
                          _dateOnly(_customEnd).isBefore(_customStart)
                              ? 'A data final não pode ser menor que a '
                                  'data inicial. Corrija as datas do '
                                  'período personalizado.'
                              : null;
                    });
                  },
                  child: Text(dates.format(_customStart)),
                ),
                const Text(' até '),
                OutlinedButton(
                  onPressed: () async {
                    final picked = await showDatePicker(
                      context: context,
                      initialDate: _customEnd,
                      firstDate:
                          DateTime.now().subtract(const Duration(days: 3650)),
                      lastDate:
                          DateTime.now().add(const Duration(days: 365)),
                    );
                    if (picked == null) return;
                    setState(() {
                      _customEnd = _dateOnly(picked);
                      _customError =
                          _customEnd.isBefore(_dateOnly(_customStart))
                              ? 'A data final não pode ser menor que a '
                                  'data inicial. Corrija as datas do '
                                  'período personalizado.'
                              : null;
                    });
                  },
                  child: Text(dates.format(_customEnd)),
                ),
              ]),
              if (_customError != null) ...[
                const SizedBox(height: 6),
                Align(
                  alignment: Alignment.centerLeft,
                  child: Text(_customError!,
                      style:
                          const TextStyle(color: Colors.red, fontSize: 13)),
                ),
              ],
            ],
            const SizedBox(height: 6),
            if (_period == 'dia' ||
                _period == 'semana' ||
                _period == 'mes') ...[
              Row(children: [
                IconButton(
                  tooltip: 'Período anterior',
                  icon: const Icon(Icons.chevron_left),
                  onPressed: () => _move(-1),
                ),
                Expanded(
                  child: Text(_periodLabel,
                      textAlign: TextAlign.center,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: const TextStyle(
                          fontSize: 14.5, fontWeight: FontWeight.bold)),
                ),
                IconButton(
                  tooltip: 'Próximo período',
                  icon: const Icon(Icons.chevron_right),
                  onPressed: () => _move(1),
                ),
              ]),
              if (!_isCurrentPeriod)
                Align(
                  child: TextButton(
                    onPressed: () =>
                        setState(() => _anchor = _dateOnly(DateTime.now())),
                    child: const Text('Voltar para hoje'),
                  ),
                ),
            ] else
              Padding(
                padding: const EdgeInsets.symmetric(vertical: 8),
                child: Text(_periodLabel,
                    textAlign: TextAlign.center,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(
                        fontSize: 14.5, fontWeight: FontWeight.bold)),
              ),"""
_rep1120(_old_filter1120, _new_filter1120, "filtro de período visível")

# Card do total mostra também a quantidade de vendas do período.
_rep1120(
    """                  const Expanded(
                    child: Text('Total do período',
                        style: TextStyle(fontSize: 14.5)),
                  ),""",
    """                  Expanded(
                    child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          const Text('Total do período',
                              style: TextStyle(fontSize: 14.5)),
                          Text(
                              periodSales.length == 1
                                  ? '1 venda no período'
                                  : '${periodSales.length} vendas no período',
                              style: const TextStyle(
                                  fontSize: 12, color: _muted)),
                        ]),
                  ),""",
    "quantidade no card do total")

s = s[:_sales_start1120] + _sales1120

for _needle1120 in ("Todo o período", "Personalizado",
                    "Período do relatório", "Quantidade de vendas",
                    "A data final não pode ser menor",
                    "Escolher produto da lista", "grátis até 50 clientes"):
    if _needle1120 not in s:
        print(f"::error::Correcao nao localizada (1.12.0): {_needle1120}",
              flush=True)
        raise SystemExit(f"Correção não localizada (1.12.0): {_needle1120}")
if "'1.11.1'" not in s:
    print("::error::Rótulo de versão não localizado (1.12.0).", flush=True)
    raise SystemExit("Rótulo de versão não localizado (1.12.0).")
s = s.replace("'1.11.1'", "'1.12.0'")
_pubspec_1120 = Path("pubspec.yaml")
_p1120 = _pubspec_1120.read_text()
if "version: 1.11.1+34" not in _p1120:
    print("::error::Versão do pubspec não localizada (1.12.0).",
          flush=True)
    raise SystemExit("Versão do pubspec não localizada (1.12.0).")
_pubspec_1120.write_text(
    _p1120.replace("version: 1.11.1+34", "version: 1.12.0+35", 1))

main.write_text(s)
print("Versão 1.12.0: filtro de período no relatório de vendas "
      "(Hoje, Semana, Mês, Todo o período e Personalizado com data "
      "inicial e final), relatório acumulado com quantidade, quebra "
      "por forma de pagamento e dias agrupados reconciliando.")

# --- 1.13.0: precificação em aba própria (Preço, depois de Produtos) ---
def _rep1130(old, new, label):
    global s
    if old not in s:
        print(f"::error::Trecho nao localizado (1.13.0): {label}", flush=True)
        raise SystemExit(f"Trecho não localizado (1.13.0): {label}")
    s = s.replace(old, new, 1)

# ToolsPage passa a servir a aba Preço (só a calculadora) e a Gestão
# (com atalho para a aba Preço), sem duplicar a precificação.
_rep1130(
    """class ToolsPage extends StatefulWidget {
  const ToolsPage({super.key, required this.store});
  final AppStore store;""",
    """class ToolsPage extends StatefulWidget {
  const ToolsPage(
      {super.key,
      required this.store,
      this.pricingOnly = false,
      this.onOpenPricing});
  final AppStore store;
  final bool pricingOnly;
  final VoidCallback? onOpenPricing;""",
    "ToolsPage com modo precificação")

_rep1130(
    """  Widget build(BuildContext context) {
    final store = widget.store;
    return ListView(padding: const EdgeInsets.all(16), children: [""",
    """  Widget build(BuildContext context) {
    final store = widget.store;
    if (widget.pricingOnly) {
      return ListView(padding: const EdgeInsets.all(16), children: [
        _pricingSection(),
        const SizedBox(height: 24),
      ]);
    }
    return ListView(padding: const EdgeInsets.all(16), children: [""",
    "aba Preço só com a calculadora")

_rep1130(
    """      OutlinedButton.icon(
        onPressed: () => _showSiteMenu(context),
        icon: const Icon(Icons.language),
        label: const Text('Site e ajuda'),
      ),
      _pricingSection(),
    ]);""",
    """      OutlinedButton.icon(
        onPressed: () => _showSiteMenu(context),
        icon: const Icon(Icons.language),
        label: const Text('Site e ajuda'),
      ),
      _sectionTitle('Precificação'),
      const Text('A calculadora de preço agora tem aba própria: '
          'toque em Preço na barra de baixo, depois de Produtos.'),
      const SizedBox(height: 10),
      OutlinedButton.icon(
        onPressed: widget.onOpenPricing,
        icon: const Icon(Icons.sell_outlined),
        label: const Text('Abrir precificação'),
      ),
    ]);""",
    "atalho de precificação na Gestão")

# Nova página na lista, entre Produtos e Gestão.
_rep1130(
    """        ProductsPage(store: widget.store),
        ToolsPage(store: widget.store),""",
    """        ProductsPage(store: widget.store),
        ToolsPage(store: widget.store, pricingOnly: true),
        ToolsPage(
            store: widget.store,
            onOpenPricing: () => setState(() => index = 4)),""",
    "página Preço entre Produtos e Gestão")

# Nova aba na barra inferior, depois de Produtos.
_rep1130(
    """            NavigationDestination(icon: Icon(Icons.inventory_2_outlined), selectedIcon: Icon(Icons.inventory_2), label: 'Produtos'),
            NavigationDestination(icon: Icon(Icons.calculate_outlined), selectedIcon: Icon(Icons.calculate), label: 'Gestão'),""",
    """            NavigationDestination(icon: Icon(Icons.inventory_2_outlined), selectedIcon: Icon(Icons.inventory_2), label: 'Produtos'),
            NavigationDestination(icon: Icon(Icons.sell_outlined), selectedIcon: Icon(Icons.sell), label: 'Preço'),
            NavigationDestination(icon: Icon(Icons.calculate_outlined), selectedIcon: Icon(Icons.calculate), label: 'Gestão'),""",
    "aba Preço na barra inferior")

# Seis abas: rótulo um pouco menor para nenhum cortar em tela estreita.
_rep1130(
    "        bottomNavigationBar: NavigationBar(selectedIndex: index,",
    "        bottomNavigationBar: NavigationBar(labelTextStyle: WidgetStateProperty.all(const TextStyle(fontSize: 11.5, fontWeight: FontWeight.w600)), selectedIndex: index,",
    "rótulo menor na barra de seis abas")

# Avatar do estabelecimento abre a Gestão (agora índice 5).
_rep1130(
    """              tooltip: 'Meu estabelecimento',
              visualDensity: VisualDensity.compact,
              onPressed: () => setState(() => index = 3),""",
    """              tooltip: 'Meu estabelecimento',
              visualDensity: VisualDensity.compact,
              onPressed: () => setState(() => index = 5),""",
    "avatar abre a Gestão")

# Atalhos da Início para a Gestão (Configurações e aviso de backup).
if s.count("onNavigate(4)") != 3:
    print("::error::Atalhos para a Gestao nao localizados (1.13.0).",
          flush=True)
    raise SystemExit("Atalhos para a Gestão não localizados (1.13.0).")
s = s.replace("onNavigate(4)", "onNavigate(5)")

for _needle1130 in ("label: 'Preço'", "Precificação inteligente",
                    "Abrir precificação", "pricingOnly: true",
                    "onNavigate(5)", "index = 5"):
    if _needle1130 not in s:
        print(f"::error::Correcao nao localizada (1.13.0): {_needle1130}",
              flush=True)
        raise SystemExit(f"Correção não localizada (1.13.0): {_needle1130}")
if s.count("_pricingSection(),") != 1:
    print("::error::Calculadora duplicada ou ausente (1.13.0).", flush=True)
    raise SystemExit("Calculadora duplicada ou ausente (1.13.0).")
if "'1.12.0'" not in s:
    print("::error::Rótulo de versão não localizado (1.13.0).", flush=True)
    raise SystemExit("Rótulo de versão não localizado (1.13.0).")
s = s.replace("'1.12.0'", "'1.13.0'")
_pubspec_1130 = Path("pubspec.yaml")
_p1130 = _pubspec_1130.read_text()
if "version: 1.12.0+35" not in _p1130:
    print("::error::Versão do pubspec não localizada (1.13.0).",
          flush=True)
    raise SystemExit("Versão do pubspec não localizada (1.13.0).")
_pubspec_1130.write_text(
    _p1130.replace("version: 1.12.0+35", "version: 1.13.0+36", 1))

main.write_text(s)
print("Versão 1.13.0: precificação em aba própria Preço, depois de "
      "Produtos (Início, Vendas, Clientes, Produtos, Preço, Gestão), "
      "calculadora completa sem duplicar e atalho na Gestão.")

# --- 1.14.0: precificação completa (custos detalhados, taxas, desconto,
# composição, salvar como produto e compartilhar cálculo) ---
def _rep1140(old, new, label):
    global s
    if old not in s:
        print(f"::error::Trecho nao localizado (1.14.0): {label}", flush=True)
        raise SystemExit(f"Trecho não localizado (1.14.0): {label}")
    s = s.replace(old, new, 1)

_rep1140(
    "  final tax = TextEditingController(text: '8');",
    "  final tax = TextEditingController(text: '8');\n"
    "  final laborCost = TextEditingController();\n"
    "  final packagingCost = TextEditingController();\n"
    "  final freightCost = TextEditingController();\n"
    "  final otherCosts = TextEditingController();\n"
    "  final cardFee = TextEditingController();\n"
    "  final commissionFee = TextEditingController();\n"
    "  final otherFees = TextEditingController();\n"
    "  final discount = TextEditingController();",
    "campos novos da precificação")
_rep1140(
    "    tax.dispose();",
    "    tax.dispose();\n"
    "    laborCost.dispose();\n"
    "    packagingCost.dispose();\n"
    "    freightCost.dispose();\n"
    "    otherCosts.dispose();\n"
    "    cardFee.dispose();\n"
    "    commissionFee.dispose();\n"
    "    otherFees.dispose();\n"
    "    discount.dispose();",
    "dispose dos campos novos")
_pricing1140 = r'''  Widget _pricingSection() {
    double? opt(TextEditingController c) =>
        c.text.trim().isEmpty ? 0 : _fieldValue(c);
    final costValue = _fieldValue(cost);
    final expensesValue = _fieldValue(expenses);
    final marginValue = _fieldValue(margin);
    final taxValue = _fieldValue(tax);
    final laborValue = opt(laborCost);
    final packagingValue = opt(packagingCost);
    final freightValue = opt(freightCost);
    final otherCostValue = opt(otherCosts);
    final cardValue = opt(cardFee);
    final commissionValue = opt(commissionFee);
    final otherFeeValue = opt(otherFees);
    final discountValue = opt(discount);
    final all = [costValue, expensesValue, marginValue, taxValue,
      laborValue, packagingValue, freightValue, otherCostValue,
      cardValue, commissionValue, otherFeeValue, discountValue];
    final fixed = n + e + (laborValue ?? 0) + (packagingValue ?? 0) +
        (freightValue ?? 0) + (otherCostValue ?? 0);
    final feeRate = t + (cardValue ?? 0) / 100 +
        (commissionValue ?? 0) / 100 + (otherFeeValue ?? 0) / 100;
    final totalRate = m + feeRate;
    final calcPrice = totalRate >= 1 ? 0.0 : fixed / (1 - totalRate);
    String? problem;
    if (all.any((v) => v == null)) {
      problem = 'Confira os campos: use só números, por exemplo 14,00. '
          'Campo opcional vazio vale zero.';
    } else if (all.any((v) => v! < 0)) {
      problem = 'Os valores não podem ser negativos. Confira os campos.';
    } else if (fixed <= 0) {
      problem = 'Informe o custo do produto ou algum custo por unidade '
          'para calcular o preço.';
    } else if (totalRate >= 1) {
      problem = 'Margem + taxas somam ${_pct(totalRate)} do preço de '
          'venda. Juntos, precisam ficar abaixo de 100%, senão não '
          'sobra nada para pagar os custos.';
    } else if ((discountValue ?? 0) >= 100) {
      problem = 'O desconto precisa ficar abaixo de 100%.';
    }
    final priceCents = (calcPrice * 100).round();
    int cents(double v) => (v * 100).round();
    final costParts = <(String, int)>[
      ('Matéria-prima / produto', cents(n)),
      if (e > 0) ('Despesas por unidade', cents(e)),
      if ((laborValue ?? 0) > 0) ('Mão de obra', cents(laborValue!)),
      if ((packagingValue ?? 0) > 0)
        ('Embalagem', cents(packagingValue!)),
      if ((freightValue ?? 0) > 0) ('Frete / entrega', cents(freightValue!)),
      if ((otherCostValue ?? 0) > 0)
        ('Outras despesas', cents(otherCostValue!)),
    ];
    final feeParts = <(String, double, int)>[
      if (t > 0) ('Tributos', t, cents(calcPrice * t)),
      if ((cardValue ?? 0) > 0)
        ('Taxa de cartão', cardValue! / 100,
            cents(calcPrice * cardValue / 100)),
      if ((commissionValue ?? 0) > 0)
        ('Comissão de marketplace / entrega', commissionValue! / 100,
            cents(calcPrice * commissionValue / 100)),
      if ((otherFeeValue ?? 0) > 0)
        ('Outras taxas', otherFeeValue! / 100,
            cents(calcPrice * otherFeeValue / 100)),
    ];
    final costsCents = costParts.fold(0, (s, p) => s + p.$2);
    final feesCents = feeParts.fold(0, (s, p) => s + p.$3);
    final profitCents = priceCents - costsCents - feesCents;
    final profitFraction = priceCents > 0 ? profitCents / priceCents : 0.0;
    final markup = fixed > 0 ? (calcPrice - fixed) / fixed : 0.0;
    final minPrice = feeRate >= 1
        ? 0.0
        : (fixed / (1 - feeRate) * 100).round() / 100;
    final maxDiscount =
        calcPrice > 0 ? (1 - minPrice / calcPrice).clamp(0.0, 1.0).toDouble() : 0.0;
    final discRate = (discountValue ?? 0) / 100;
    final discPrice = calcPrice * (1 - discRate);
    final discProfit = discPrice * (1 - feeRate) - fixed;
    String shareText() {
      final b = StringBuffer()
        ..writeln('*Cálculo de preço — Fiado Livre*');
      for (final p in costParts) {
        b.writeln('${p.$1}: ${money.format(p.$2 / 100)}');
      }
      b.writeln('Custo total por unidade: ${money.format(costsCents / 100)}');
      for (final p in feeParts) {
        b.writeln('${p.$1} (${_pct(p.$2)}): ${money.format(p.$3 / 100)}');
      }
      b
        ..writeln('Margem desejada: ${_pct(m)}')
        ..writeln('*Preço de venda sugerido: ${money.format(priceCents / 100)}*')
        ..writeln('Lucro por unidade: ${money.format(profitCents / 100)} '
            '(${_pct(profitFraction)} do preço)')
        ..writeln('Markup sobre os custos: ${_pct(markup)}')
        ..writeln('Preço mínimo sem prejuízo: ${money.format(minPrice)}');
      if (discRate > 0) {
        b
          ..writeln('Com desconto de ${_pct(discRate)}: '
              '${money.format(discPrice)}')
          ..writeln('Lucro com desconto: ${money.format(discProfit)}');
      }
      return b.toString().trim();
    }

    Future<void> saveAsProduct() async {
      final name = TextEditingController();
      String? error;
      final chosen = await showDialog<String>(
        context: context,
        builder: (ctx) => StatefulBuilder(
          builder: (ctx, setDialogState) => AlertDialog(
            title: const Text('Salvar como produto'),
            content: Column(mainAxisSize: MainAxisSize.min, children: [
              Text('Preço sugerido: ${money.format(priceCents / 100)}. '
                  'Ele entra na aba Produtos para usar no fiado.'),
              const SizedBox(height: 12),
              TextField(
                controller: name,
                autofocus: true,
                textCapitalization: TextCapitalization.sentences,
                onChanged: (_) => setDialogState(() => error = null),
                decoration: const InputDecoration(
                    labelText: 'Nome do produto',
                    hintText: 'Ex.: sabonete'),
              ),
              if (error != null) ...[
                const SizedBox(height: 10),
                Align(
                  alignment: Alignment.centerLeft,
                  child: Text(error!,
                      style: const TextStyle(
                          color: Colors.red, fontWeight: FontWeight.w600)),
                ),
              ],
            ]),
            actions: [
              TextButton(
                  onPressed: () => Navigator.pop(ctx),
                  child: const Text('Cancelar')),
              FilledButton(
                onPressed: () {
                  if (name.text.trim().isEmpty) {
                    setDialogState(
                        () => error = 'Informe o nome do produto.');
                    return;
                  }
                  Navigator.pop(ctx, name.text.trim());
                },
                child: const Text('Salvar produto'),
              ),
            ],
          ),
        ),
      );
      Future<void>.delayed(const Duration(milliseconds: 300), name.dispose);
      if (chosen == null || !mounted) return;
      final priceValue = priceCents / 100;
      Product? existing;
      for (final p in widget.store.products) {
        if (p.name.trim().toLowerCase() == chosen.toLowerCase()) {
          existing = p;
          break;
        }
      }
      if (existing != null) {
        final update = await showDialog<bool>(
          context: context,
          builder: (ctx) => AlertDialog(
            title: const Text('Produto já existe'),
            content: Text('Já existe "${existing!.name}" na lista por '
                '${money.format(existing!.price)}. Atualizar o preço para '
                '${money.format(priceValue)}?'),
            actions: [
              TextButton(
                  onPressed: () => Navigator.pop(ctx, false),
                  child: const Text('Não atualizar')),
              FilledButton(
                  onPressed: () => Navigator.pop(ctx, true),
                  child: const Text('Atualizar preço')),
            ],
          ),
        );
        if (update != true || !mounted) return;
        widget.store
            .updateProduct(existing, name: existing.name, price: priceValue);
      } else {
        widget.store.addProduct(chosen, priceValue);
      }
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(
            content: Text('Produto "$chosen" salvo na aba Produtos por '
                '${money.format(priceValue)}.')));
      }
    }

    Widget legend(String label, int valueCents, Color color) => Padding(
          padding: const EdgeInsets.only(top: 4),
          child: Row(children: [
            Container(
                width: 12,
                height: 12,
                decoration: BoxDecoration(
                    color: color, borderRadius: BorderRadius.circular(3))),
            const SizedBox(width: 8),
            Expanded(child: Text(label)),
            Text(
                '${money.format(valueCents / 100)} '
                '(${_pct(priceCents > 0 ? valueCents / priceCents : 0)})',
                style: const TextStyle(fontWeight: FontWeight.w600)),
          ]),
        );

    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      _sectionTitle('Precificação inteligente'),
      const Text(
          'Descubra por quanto vender para sobrar o lucro que você quer. '
          'Comece pelo simples e detalhe os custos e taxas se precisar. '
          'Simulação gerencial: confirme alíquotas e tratamento fiscal '
          'com seu contador.'),
      const SizedBox(height: 14),
      _numberField(
          'Matéria-prima / produto (R\$)', cost, () => setState(() {})),
      _numberField(
          'Despesas por unidade (R\$)', expenses, () => setState(() {})),
      _sectionTitle('Custos detalhados (opcional)'),
      const Text('Preencha só o que tiver. Vazio vale zero.',
          style: TextStyle(fontSize: 13, color: Colors.black54)),
      const SizedBox(height: 10),
      _numberField('Mão de obra por unidade (R\$)', laborCost,
          () => setState(() {})),
      _numberField('Embalagem por unidade (R\$)', packagingCost,
          () => setState(() {})),
      _numberField('Frete / entrega por unidade (R\$)', freightCost,
          () => setState(() {})),
      _numberField(
          'Outras despesas por unidade (R\$)', otherCosts,
          () => setState(() {})),
      _sectionTitle('Lucro e taxas da venda'),
      _numberField('Margem desejada (%)', margin, () => setState(() {})),
      const Padding(
        padding: EdgeInsets.only(bottom: 10),
        child: Text(
            'Margem é a parte do preço de venda que sobra de lucro para '
            'você. Margem de 30% quer dizer que, de cada R\$ 100 '
            'vendidos, R\$ 30 são lucro. Não é o mesmo que só aumentar '
            'o custo em 30%.',
            style: TextStyle(fontSize: 13, color: Colors.black54)),
      ),
      _numberField(
          'Tributos estimados sobre venda (%)', tax, () => setState(() {})),
      _numberField('Taxa de cartão (%) (opcional)', cardFee,
          () => setState(() {})),
      _numberField('Comissão de marketplace / entrega (%) (opcional)',
          commissionFee, () => setState(() {})),
      _numberField(
          'Outras taxas (%) (opcional)', otherFees, () => setState(() {})),
      _numberField('Simular desconto (%) (opcional)', discount,
          () => setState(() {})),
      const SizedBox(height: 12),
      if (problem != null)
        _pricingWarning(problem)
      else
        Container(
          padding: const EdgeInsets.all(18),
          decoration: BoxDecoration(
              color: const Color(0xFFE5F5E9),
              borderRadius: BorderRadius.circular(18)),
          child:
              Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            const Text('PREÇO DE VENDA SUGERIDO',
                style: TextStyle(
                    color: Color(0xFF176B37), fontWeight: FontWeight.bold)),
            const SizedBox(height: 6),
            Text(money.format(priceCents / 100),
                style: const TextStyle(
                    fontSize: 30,
                    fontWeight: FontWeight.bold,
                    color: Color(0xFF176B37))),
            const SizedBox(height: 8),
            const Text('De onde sai esse preço:',
                style: TextStyle(fontWeight: FontWeight.bold)),
            for (final p in costParts) _priceRow(p.$1, p.$2),
            _priceRow('Custo total por unidade', costsCents, bold: true),
            for (final p in feeParts)
              _priceRow('${p.$1} (${_pct(p.$2)} do preço)', p.$3),
            _priceRow(
                'Lucro que sobra para você (${_pct(profitFraction)} do preço)',
                profitCents,
                color: const Color(0xFF176B37)),
            const Divider(),
            _priceRow('Total = preço sugerido', priceCents, bold: true),
            const SizedBox(height: 12),
            const Text('Composição do preço',
                style: TextStyle(fontWeight: FontWeight.bold)),
            const SizedBox(height: 8),
            ClipRRect(
              borderRadius: BorderRadius.circular(8),
              child: Row(children: [
                Expanded(
                    flex: costsCents <= 0 ? 1 : costsCents,
                    child: Container(
                        height: 18, color: const Color(0xFF5B8DEF))),
                Expanded(
                    flex: feesCents <= 0 ? 1 : feesCents,
                    child: Container(
                        height: 18, color: const Color(0xFFF2A93B))),
                Expanded(
                    flex: profitCents <= 0 ? 1 : profitCents,
                    child: Container(
                        height: 18, color: const Color(0xFF176B37))),
              ]),
            ),
            legend('Custos', costsCents, const Color(0xFF5B8DEF)),
            legend('Taxas da venda', feesCents, const Color(0xFFF2A93B)),
            legend('Lucro', profitCents, const Color(0xFF176B37)),
            const SizedBox(height: 10),
            Text('Lucro por unidade: ${money.format(profitCents / 100)} '
                '(${_pct(profitFraction)} do preço). '
                'Markup sobre os custos: ${_pct(markup)}.'),
            const SizedBox(height: 6),
            Text(
                'Preço mínimo para não ter prejuízo: '
                '${money.format(minPrice)} (cobre custos e taxas, com '
                'lucro zero). Abaixo disso, você perde dinheiro em cada '
                'venda.'),
            const SizedBox(height: 6),
            Text(
                'Vendendo 10 unidades nesse preço, o lucro é '
                '${money.format(profitCents * 10 / 100)}; em 100 '
                'unidades, ${money.format(profitCents * 100 / 100)}.'),
            if (discRate > 0) ...[
              const SizedBox(height: 12),
              Container(
                width: double.infinity,
                padding: const EdgeInsets.all(14),
                decoration: BoxDecoration(
                    color: discProfit > 0
                        ? const Color(0xFFFFFFFF)
                        : const Color(0xFFFFEBEE),
                    borderRadius: BorderRadius.circular(14)),
                child: Text(
                  discProfit > 0
                      ? 'Com desconto de ${_pct(discRate)}, o preço fica '
                          '${money.format(discPrice)} e ainda sobram '
                          '${money.format(discProfit)} de lucro por '
                          'unidade. Desconto máximo sem prejuízo: '
                          '${_pct(maxDiscount)}.'
                      : 'Atenção: desconto de ${_pct(discRate)} deixa o '
                          'preço em ${money.format(discPrice)} e '
                          '${discProfit < 0 ? 'dá prejuízo de ${money.format(-discProfit)}' : 'zera o lucro'} '
                          'por unidade. Desconto máximo sem prejuízo: '
                          '${_pct(maxDiscount)}.',
                  style: TextStyle(
                      fontWeight: FontWeight.w600,
                      color: discProfit > 0
                          ? const Color(0xFF176B37)
                          : const Color(0xFFB71C1C)),
                ),
              ),
            ],
            const SizedBox(height: 14),
            FilledButton.icon(
              onPressed: saveAsProduct,
              icon: const Icon(Icons.inventory_2_outlined),
              label: const Text('Salvar como produto'),
            ),
            const SizedBox(height: 8),
            OutlinedButton.icon(
              onPressed: () =>
                  _shareTextDialog(context, 'Cálculo de preço', shareText()),
              icon: const Icon(Icons.share_outlined),
              label: const Text('Compartilhar cálculo'),
            ),
          ]),
        ),
    ]);
  }
'''
s, _pricing_count = re.subn(
    r"  Widget _pricingSection\(\) \{.*?(?=\n  Widget _sectionTitle\()",
    lambda match: _pricing1140.rstrip(),
    s, count=1, flags=re.S)
if _pricing_count != 1:
    print("::error::Secao de precificacao nao localizada (1.14.0).", flush=True)
    raise SystemExit("Seção de precificação não localizada (1.14.0).")
for _needle1140 in ("Custos detalhados (opcional)", "Taxa de cartão",
                    "Comissão de marketplace", "Simular desconto",
                    "Composição do preço", "Salvar como produto",
                    "Compartilhar cálculo", "Markup sobre os custos",
                    "Desconto máximo sem prejuízo"):
    if _needle1140 not in s:
        print(f"::error::Correcao nao localizada (1.14.0): {_needle1140}",
              flush=True)
        raise SystemExit(f"Correção não localizada (1.14.0): {_needle1140}")
if "'1.13.0'" not in s:
    print("::error::Rótulo de versão não localizado (1.14.0).", flush=True)
    raise SystemExit("Rótulo de versão não localizado (1.14.0).")
s = s.replace("'1.13.0'", "'1.14.0'")
_pubspec_1140 = Path("pubspec.yaml")
_p1140 = _pubspec_1140.read_text()
if "version: 1.13.0+36" not in _p1140:
    print("::error::Versão do pubspec não localizada (1.14.0).", flush=True)
    raise SystemExit("Versão do pubspec não localizada (1.14.0).")
_pubspec_1140.write_text(
    _p1140.replace("version: 1.13.0+36", "version: 1.14.0+37", 1))
main.write_text(s)
print("Versão 1.14.0: precificação completa com custos detalhados, "
      "taxas separadas, composição do preço, simulação de desconto, "
      "salvar como produto e compartilhar cálculo.")

# --- 1.15.0: fontes menores/compactas, precificação explicada com
# ajudante matéria-prima total/unidades e campos vazios com marca
# d'água (exemplo só ao tocar em "Ver exemplo") ---
def _rep1150(old, new, label):
    global s
    if old not in s:
        print(f"::error::Trecho nao localizado (1.15.0): {label}", flush=True)
        raise SystemExit(f"Trecho não localizado (1.15.0): {label}")
    s = s.replace(old, new, 1)

# 1) Tema mais compacto: fonte e espaçamento menores de forma
# uniforme, mantendo alvos tocáveis (botões 44, campos densos).
_rep1150(
    """      textTheme: const TextTheme(
        titleLarge: TextStyle(
            fontSize: 19, fontWeight: FontWeight.w800, color: _ink),
        titleMedium: TextStyle(
            fontSize: 15.5, fontWeight: FontWeight.w700, color: _ink),
        bodyLarge: TextStyle(fontSize: 14.5, color: _ink, height: 1.35),
        bodyMedium: TextStyle(fontSize: 13.5, color: _ink, height: 1.35),
        bodySmall: TextStyle(fontSize: 11.5, color: _muted, height: 1.3),
        labelLarge: TextStyle(fontSize: 14, fontWeight: FontWeight.w700),
      ),""",
    """      textTheme: const TextTheme(
        titleLarge: TextStyle(
            fontSize: 17.5, fontWeight: FontWeight.w800, color: _ink),
        titleMedium: TextStyle(
            fontSize: 14.5, fontWeight: FontWeight.w700, color: _ink),
        bodyLarge: TextStyle(fontSize: 13.5, color: _ink, height: 1.3),
        bodyMedium: TextStyle(fontSize: 12.5, color: _ink, height: 1.3),
        bodySmall: TextStyle(fontSize: 11, color: _muted, height: 1.25),
        labelLarge: TextStyle(fontSize: 13, fontWeight: FontWeight.w700),
      ),""",
    "escala tipográfica compacta")
_rep1150("            fontSize: 20,\n            fontWeight: FontWeight.w800,\n            color: _ink,\n            letterSpacing: -0.5),",
         "            fontSize: 18.5,\n            fontWeight: FontWeight.w800,\n            color: _ink,\n            letterSpacing: -0.5),",
         "título da barra menor")
_rep1150(
    """        contentPadding:
            const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
        labelStyle: const TextStyle(color: _muted, fontWeight: FontWeight.w600),
        hintStyle: const TextStyle(color: Color(0xFF93A696)),""",
    """        contentPadding:
            const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
        labelStyle: const TextStyle(
            color: _muted, fontWeight: FontWeight.w600, fontSize: 12.5),
        hintStyle:
            const TextStyle(color: Color(0xFF93A696), fontSize: 12.5),
        helperStyle: const TextStyle(color: _muted, fontSize: 11, height: 1.25),""",
    "campos compactos")
_rep1150(
    """          minimumSize: const Size(0, 46),
          padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 11),
          textStyle: const TextStyle(fontSize: 14.5, fontWeight: FontWeight.w700),""",
    """          minimumSize: const Size(0, 44),
          padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 9),
          textStyle: const TextStyle(fontSize: 13.5, fontWeight: FontWeight.w700),""",
    "botão principal compacto")
_rep1150(
    """          minimumSize: const Size(0, 46),
          padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 11),
          textStyle: const TextStyle(fontSize: 14, fontWeight: FontWeight.w600),""",
    """          minimumSize: const Size(0, 44),
          padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 9),
          textStyle: const TextStyle(fontSize: 13, fontWeight: FontWeight.w600),""",
    "botão secundário compacto")
_rep1150(
    """        titleTextStyle: const TextStyle(
            fontSize: 17.5, fontWeight: FontWeight.w800, color: _ink),
        contentTextStyle:
            const TextStyle(fontSize: 14, color: _ink, height: 1.4),
        actionsPadding: const EdgeInsets.fromLTRB(16, 0, 16, 16),
        insetPadding: const EdgeInsets.symmetric(horizontal: 20, vertical: 24),""",
    """        titleTextStyle: const TextStyle(
            fontSize: 16, fontWeight: FontWeight.w800, color: _ink),
        contentTextStyle:
            const TextStyle(fontSize: 13, color: _ink, height: 1.35),
        actionsPadding: const EdgeInsets.fromLTRB(12, 0, 12, 12),
        insetPadding: const EdgeInsets.symmetric(horizontal: 14, vertical: 16),""",
    "diálogos compactos")
_rep1150(
    """  Widget _sectionTitle(String title) => Padding(
        padding: const EdgeInsets.only(top: 20, bottom: 9),""",
    """  Widget _sectionTitle(String title) => Padding(
        padding: const EdgeInsets.only(top: 14, bottom: 6),""",
    "título de seção compacto")
_rep1150(
    """            width: 5,
            height: 20,""",
    """            width: 5,
            height: 16,""",
    "barrinha de seção menor")
_rep1150(
    """                style: const TextStyle(
                    fontSize: 17,
                    fontWeight: FontWeight.w800,
                    color: _ink)),""",
    """                style: const TextStyle(
                    fontSize: 15.5,
                    fontWeight: FontWeight.w800,
                    color: _ink)),""",
    "fonte do título de seção")
_rep1150(
    """      return ListView(padding: const EdgeInsets.all(16), children: [
        _pricingSection(),
        const SizedBox(height: 24),
      ]);""",
    """      return ListView(padding: const EdgeInsets.fromLTRB(14, 10, 14, 16), children: [
        _pricingSection(),
        const SizedBox(height: 16),
      ]);""",
    "aba Preço compacta")

# Linhas do detalhamento de preço menores.
_rep1150(
    """            child: Text(label,
                style: TextStyle(
                    fontWeight: bold ? FontWeight.bold : FontWeight.normal,
                    color: color)),""",
    """            child: Text(label,
                style: TextStyle(
                    fontSize: 12.5,
                    fontWeight: bold ? FontWeight.bold : FontWeight.normal,
                    color: color)),""",
    "rótulo do detalhamento menor")
_rep1150(
    """              style: TextStyle(
                  fontWeight: bold ? FontWeight.bold : FontWeight.w600,
                  color: color)),""",
    """              style: TextStyle(
                  fontSize: 12.5,
                  fontWeight: bold ? FontWeight.bold : FontWeight.w600,
                  color: color)),""",
    "valor do detalhamento menor")

# 2) Novo/Editar fiado compacto: vários itens legíveis rolando.
_rep1150("        padding: const EdgeInsets.fromLTRB(12, 8, 12, 12),",
         "        padding: const EdgeInsets.fromLTRB(10, 6, 10, 9),",
         "cartão do item compacto")
_rep1150(
    """                padding: const EdgeInsets.only(bottom: 10),
                child: Text('Item ${i + 1}',
                  style: const TextStyle(
                      fontSize: 13.5, fontWeight: FontWeight.w800)),""",
    """                padding: const EdgeInsets.only(bottom: 6),
                child: Text('Item ${i + 1}',
                  style: const TextStyle(
                      fontSize: 12.5, fontWeight: FontWeight.w800)),""",
    "título do item menor")
_rep1150(
    """          TextField(
            controller: drafts[i].description,
            textCapitalization: TextCapitalization.sentences,
            onChanged: (_) => onChanged(),
            decoration: const InputDecoration(
                labelText: 'Produto / descrição',
                hintText: 'Ex.: sabonete'),
          ),
          const SizedBox(height: 8),""",
    """          TextField(
            controller: drafts[i].description,
            textCapitalization: TextCapitalization.sentences,
            style: const TextStyle(fontSize: 13.5),
            onChanged: (_) => onChanged(),
            decoration: const InputDecoration(
                isDense: true,
                contentPadding:
                    EdgeInsets.symmetric(horizontal: 12, vertical: 10),
                labelText: 'Produto / descrição',
                hintText: 'Ex.: sabonete'),
          ),
          const SizedBox(height: 6),""",
    "campo de produto compacto")
_rep1150(
    """            child: FilledButton.icon(
              onPressed: () async {
                final product = await _pickProduct(context, store);""",
    """            child: FilledButton.icon(
              style: FilledButton.styleFrom(
                  minimumSize: const Size(0, 40),
                  padding:
                      const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
                  textStyle: const TextStyle(
                      fontSize: 13, fontWeight: FontWeight.w700)),
              onPressed: () async {
                final product = await _pickProduct(context, store);""",
    "botão da lista compacto")
_rep1150(
    """          Row(children: [
            Expanded(
              child: TextField(
                controller: drafts[i].quantity,""",
    """          const SizedBox(height: 6),
          Row(children: [
            Expanded(
              flex: 4,
              child: TextField(
                controller: drafts[i].quantity,
                style: const TextStyle(fontSize: 13.5),""",
    "quantidade compacta")
_rep1150(
    """                decoration: const InputDecoration(
                    labelText: 'Quantidade', hintText: 'Ex.: 2'),
              ),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: TextField(
                controller: drafts[i].unitPrice,""",
    """                decoration: const InputDecoration(
                    isDense: true,
                    contentPadding:
                        EdgeInsets.symmetric(horizontal: 10, vertical: 10),
                    labelText: 'Quantidade', hintText: 'Ex.: 2'),
              ),
            ),
            const SizedBox(width: 8),
            Expanded(
              flex: 5,
              child: TextField(
                controller: drafts[i].unitPrice,
                style: const TextStyle(fontSize: 13.5),""",
    "valor compacto")
_rep1150(
    """                decoration: const InputDecoration(
                    labelText: 'Valor de cada um (R\\$)',
                    hintText: 'Ex.: 14,00',
                    prefixText: 'R\\$ '),""",
    """                decoration: const InputDecoration(
                    isDense: true,
                    contentPadding:
                        EdgeInsets.symmetric(horizontal: 10, vertical: 10),
                    labelText: 'Valor de cada um',
                    hintText: 'Ex.: 14,00',
                    prefixText: 'R\\$ '),""",
    "rótulo do valor sem truncar")
_rep1150(
    """          const SizedBox(height: 6),
          Text(
            drafts[i].subtotal == null""",
    """          const SizedBox(height: 5),
          Text(
            drafts[i].subtotal == null""",
    "conta do item compacta")
_rep1150(
    """            style: const TextStyle(
                fontSize: 13,
                fontWeight: FontWeight.w700,
                color: _brandDark),""",
    """            style: const TextStyle(
                fontSize: 12,
                fontWeight: FontWeight.w700,
                color: _brandDark),""",
    "fonte da conta do item")
_rep1150("      const SizedBox(height: 10),\n    ],\n    Align(\n      alignment: Alignment.centerLeft,\n      child: OutlinedButton.icon(",
         "      const SizedBox(height: 8),\n    ],\n    Align(\n      alignment: Alignment.centerLeft,\n      child: OutlinedButton.icon(",
         "espaço entre itens menor")
_rep1150(
    """    const SizedBox(height: 12),
    Container(
      width: double.infinity,
      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),""",
    """    const SizedBox(height: 9),
    Container(
      width: double.infinity,
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 9),""",
    "total da compra compacto")
_rep1150(
    """            style: const TextStyle(
                fontSize: 14.5,
                fontWeight: FontWeight.w800,
                color: _brandDark),""",
    """            style: const TextStyle(
                fontSize: 13,
                fontWeight: FontWeight.w800,
                color: _brandDark),""",
    "fonte do total da compra")
_rep1150("    insetPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 24),\n    title: const Text('Novo fiado'),",
         "    insetPadding: const EdgeInsets.symmetric(horizontal: 12, vertical: 16),\n    title: const Text('Novo fiado'),",
         "diálogo Novo fiado mais largo")

# 3) Precificação: campos vazios, marca d'água, R$/% e ajudas.
_rep1150(
    """  final cost = TextEditingController(text: '50');
  final expenses = TextEditingController(text: '5');
  final margin = TextEditingController(text: '30');
  final tax = TextEditingController(text: '8');""",
    """  final cost = TextEditingController();
  final expenses = TextEditingController();
  final margin = TextEditingController();
  final tax = TextEditingController();
  final rawTotal = TextEditingController();
  final rawUnits = TextEditingController();""",
    "campos da precificação vazios")
_rep1150(
    """    discount.dispose();
    shopName.dispose();""",
    """    discount.dispose();
    rawTotal.dispose();
    rawUnits.dispose();
    shopName.dispose();""",
    "dispose do ajudante")
_rep1150(
    """Widget _numberField(String label, TextEditingController c, [VoidCallback? changed]) => Padding(
  padding: const EdgeInsets.only(bottom: 12),
  child: TextField(controller: c, keyboardType: const TextInputType.numberWithOptions(decimal: true),
    decoration: InputDecoration(labelText: label),
    onChanged: (_) => changed?.call()));""",
    """Widget _numberField(String label, TextEditingController c,
        [VoidCallback? changed,
        String? hint,
        String? helper,
        String? prefix,
        String? suffix]) =>
    Padding(
      padding: const EdgeInsets.only(bottom: 8),
      child: TextField(
        controller: c,
        style: const TextStyle(fontSize: 13.5),
        keyboardType: const TextInputType.numberWithOptions(decimal: true),
        decoration: InputDecoration(
          isDense: true,
          contentPadding:
              const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
          labelText: label,
          hintText: hint,
          helperText: helper,
          helperMaxLines: 3,
          prefixText: prefix,
          suffixText: suffix,
        ),
        onChanged: (_) => changed?.call(),
      ),
    );""",
    "campo numérico com marca d'água e ajuda")

_pricing1150 = r'''
  Widget _pricingSection() {
    double? opt(TextEditingController c) =>
        c.text.trim().isEmpty ? 0 : _fieldValue(c);
    final costValue = opt(cost);
    final expensesValue = opt(expenses);
    final marginValue = opt(margin);
    final taxValue = opt(tax);
    final rawTotalValue = opt(rawTotal);
    final rawUnitsValue = opt(rawUnits);
    final rawUnitCost = (rawTotalValue != null &&
            rawUnitsValue != null &&
            rawTotalValue > 0 &&
            rawUnitsValue > 0)
        ? rawTotalValue / rawUnitsValue
        : null;
    final nothingFilled = [cost, expenses, margin, tax, laborCost,
      packagingCost, freightCost, otherCosts, cardFee, commissionFee,
      otherFees].every((c) => c.text.trim().isEmpty);
    final laborValue = opt(laborCost);
    final packagingValue = opt(packagingCost);
    final freightValue = opt(freightCost);
    final otherCostValue = opt(otherCosts);
    final cardValue = opt(cardFee);
    final commissionValue = opt(commissionFee);
    final otherFeeValue = opt(otherFees);
    final discountValue = opt(discount);
    final all = [costValue, expensesValue, marginValue, taxValue,
      laborValue, packagingValue, freightValue, otherCostValue,
      cardValue, commissionValue, otherFeeValue, discountValue];
    final fixed = n + e + (laborValue ?? 0) + (packagingValue ?? 0) +
        (freightValue ?? 0) + (otherCostValue ?? 0);
    final feeRate = t + (cardValue ?? 0) / 100 +
        (commissionValue ?? 0) / 100 + (otherFeeValue ?? 0) / 100;
    final totalRate = m + feeRate;
    final calcPrice = totalRate >= 1 ? 0.0 : fixed / (1 - totalRate);
    String? problem;
    if (all.any((v) => v == null)) {
      problem = 'Confira os campos: use só números, por exemplo 14,00. '
          'Campo opcional vazio vale zero.';
    } else if (all.any((v) => v! < 0)) {
      problem = 'Os valores não podem ser negativos. Confira os campos.';
    } else if (nothingFilled) {
      problem = 'Preencha os campos para calcular. Comece pela '
          'matéria-prima / produto e pela margem que você quer, ou '
          'toque em Ver exemplo para ver uma conta pronta.';
    } else if (fixed <= 0) {
      problem = 'Informe a matéria-prima / produto ou algum custo por '
          'unidade para calcular o preço.';
    } else if (totalRate >= 1) {
      problem = 'Margem + taxas somam ${_pct(totalRate)} do preço de '
          'venda. Juntos, precisam ficar abaixo de 100%, senão não '
          'sobra nada para pagar os custos.';
    } else if ((discountValue ?? 0) >= 100) {
      problem = 'O desconto precisa ficar abaixo de 100%.';
    }
    final priceCents = (calcPrice * 100).round();
    int cents(double v) => (v * 100).round();
    final costParts = <(String, int)>[
      ('Matéria-prima / produto', cents(n)),
      if (e > 0) ('Despesas por unidade', cents(e)),
      if ((laborValue ?? 0) > 0) ('Mão de obra', cents(laborValue!)),
      if ((packagingValue ?? 0) > 0)
        ('Embalagem', cents(packagingValue!)),
      if ((freightValue ?? 0) > 0) ('Frete / entrega', cents(freightValue!)),
      if ((otherCostValue ?? 0) > 0)
        ('Outras despesas', cents(otherCostValue!)),
    ];
    final feeParts = <(String, double, int)>[
      if (t > 0) ('Tributos', t, cents(calcPrice * t)),
      if ((cardValue ?? 0) > 0)
        ('Taxa de cartão', cardValue! / 100,
            cents(calcPrice * cardValue / 100)),
      if ((commissionValue ?? 0) > 0)
        ('Comissão de marketplace / entrega', commissionValue! / 100,
            cents(calcPrice * commissionValue / 100)),
      if ((otherFeeValue ?? 0) > 0)
        ('Outras taxas', otherFeeValue! / 100,
            cents(calcPrice * otherFeeValue / 100)),
    ];
    final costsCents = costParts.fold(0, (s, p) => s + p.$2);
    final feesCents = feeParts.fold(0, (s, p) => s + p.$3);
    final profitCents = priceCents - costsCents - feesCents;
    final profitFraction = priceCents > 0 ? profitCents / priceCents : 0.0;
    final markup = fixed > 0 ? (calcPrice - fixed) / fixed : 0.0;
    final minPrice = feeRate >= 1
        ? 0.0
        : (fixed / (1 - feeRate) * 100).round() / 100;
    final maxDiscount =
        calcPrice > 0 ? (1 - minPrice / calcPrice).clamp(0.0, 1.0).toDouble() : 0.0;
    final discRate = (discountValue ?? 0) / 100;
    final discPrice = calcPrice * (1 - discRate);
    final discProfit = discPrice * (1 - feeRate) - fixed;
    String shareText() {
      final b = StringBuffer()
        ..writeln('*Cálculo de preço — Fiado Livre*');
      for (final p in costParts) {
        b.writeln('${p.$1}: ${money.format(p.$2 / 100)}');
      }
      b.writeln('Custo total por unidade: ${money.format(costsCents / 100)}');
      for (final p in feeParts) {
        b.writeln('${p.$1} (${_pct(p.$2)}): ${money.format(p.$3 / 100)}');
      }
      b
        ..writeln('Margem desejada: ${_pct(m)}')
        ..writeln('*Preço de venda sugerido: ${money.format(priceCents / 100)}*')
        ..writeln('Lucro por unidade: ${money.format(profitCents / 100)} '
            '(${_pct(profitFraction)} do preço)')
        ..writeln('Markup sobre os custos: ${_pct(markup)}')
        ..writeln('Preço mínimo sem prejuízo: ${money.format(minPrice)}');
      if (discRate > 0) {
        b
          ..writeln('Com desconto de ${_pct(discRate)}: '
              '${money.format(discPrice)}')
          ..writeln('Lucro com desconto: ${money.format(discProfit)}');
      }
      return b.toString().trim();
    }

    Future<void> saveAsProduct() async {
      final name = TextEditingController();
      String? error;
      final chosen = await showDialog<String>(
        context: context,
        builder: (ctx) => StatefulBuilder(
          builder: (ctx, setDialogState) => AlertDialog(
            title: const Text('Salvar como produto'),
            content: Column(mainAxisSize: MainAxisSize.min, children: [
              Text('Preço sugerido: ${money.format(priceCents / 100)}. '
                  'Ele entra na aba Produtos para usar no fiado.'),
              const SizedBox(height: 12),
              TextField(
                controller: name,
                autofocus: true,
                textCapitalization: TextCapitalization.sentences,
                onChanged: (_) => setDialogState(() => error = null),
                decoration: const InputDecoration(
                    labelText: 'Nome do produto',
                    hintText: 'Ex.: sabonete'),
              ),
              if (error != null) ...[
                const SizedBox(height: 10),
                Align(
                  alignment: Alignment.centerLeft,
                  child: Text(error!,
                      style: const TextStyle(
                          color: Colors.red, fontWeight: FontWeight.w600)),
                ),
              ],
            ]),
            actions: [
              TextButton(
                  onPressed: () => Navigator.pop(ctx),
                  child: const Text('Cancelar')),
              FilledButton(
                onPressed: () {
                  if (name.text.trim().isEmpty) {
                    setDialogState(
                        () => error = 'Informe o nome do produto.');
                    return;
                  }
                  Navigator.pop(ctx, name.text.trim());
                },
                child: const Text('Salvar produto'),
              ),
            ],
          ),
        ),
      );
      Future<void>.delayed(const Duration(milliseconds: 300), name.dispose);
      if (chosen == null || !mounted) return;
      final priceValue = priceCents / 100;
      Product? existing;
      for (final p in widget.store.products) {
        if (p.name.trim().toLowerCase() == chosen.toLowerCase()) {
          existing = p;
          break;
        }
      }
      if (existing != null) {
        final update = await showDialog<bool>(
          context: context,
          builder: (ctx) => AlertDialog(
            title: const Text('Produto já existe'),
            content: Text('Já existe "${existing!.name}" na lista por '
                '${money.format(existing!.price)}. Atualizar o preço para '
                '${money.format(priceValue)}?'),
            actions: [
              TextButton(
                  onPressed: () => Navigator.pop(ctx, false),
                  child: const Text('Não atualizar')),
              FilledButton(
                  onPressed: () => Navigator.pop(ctx, true),
                  child: const Text('Atualizar preço')),
            ],
          ),
        );
        if (update != true || !mounted) return;
        widget.store
            .updateProduct(existing, name: existing.name, price: priceValue);
      } else {
        widget.store.addProduct(chosen, priceValue);
      }
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(
            content: Text('Produto "$chosen" salvo na aba Produtos por '
                '${money.format(priceValue)}.')));
      }
    }

    Widget legend(String label, int valueCents, Color color) => Padding(
          padding: const EdgeInsets.only(top: 4),
          child: Row(children: [
            Container(
                width: 12,
                height: 12,
                decoration: BoxDecoration(
                    color: color, borderRadius: BorderRadius.circular(3))),
            const SizedBox(width: 8),
            Expanded(child: Text(label)),
            Text(
                '${money.format(valueCents / 100)} '
                '(${_pct(priceCents > 0 ? valueCents / priceCents : 0)})',
                style: const TextStyle(fontWeight: FontWeight.w600)),
          ]),
        );

    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      _sectionTitle('Precificação inteligente'),
      const Text(
          'Descubra por quanto vender para sobrar o lucro que você quer. '
          'Os campos começam vazios: preencha só os seus valores. '
          'Simulação gerencial: confirme alíquotas e tratamento fiscal '
          'com seu contador.',
          style: TextStyle(fontSize: 12.5, height: 1.3)),
      const SizedBox(height: 8),
      Align(
        alignment: Alignment.centerLeft,
        child: OutlinedButton.icon(
          style: OutlinedButton.styleFrom(
              minimumSize: const Size(0, 40),
              padding:
                  const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
              textStyle:
                  const TextStyle(fontSize: 13, fontWeight: FontWeight.w700)),
          onPressed: () => setState(() {
            cost.text = '50,00';
            expenses.text = '5,00';
            margin.text = '30';
            tax.text = '8';
            for (final c in [laborCost, packagingCost, freightCost,
              otherCosts, cardFee, commissionFee, otherFees, discount,
              rawTotal, rawUnits]) {
              c.clear();
            }
          }),
          icon: const Icon(Icons.visibility_outlined, size: 18),
          label: const Text('Ver exemplo'),
        ),
      ),
      const SizedBox(height: 4),
      _numberField('Matéria-prima / produto', cost, () => setState(() {}),
          'Ex.: R\$ 50,00',
          'Quanto do material ou do produto comprado entra em cada '
              'unidade vendida. Se comprou pronto, é o preço de compra '
              'de cada um.',
          'R\$ '),
      Container(
        width: double.infinity,
        padding: const EdgeInsets.fromLTRB(12, 10, 12, 4),
        decoration: BoxDecoration(
            color: const Color(0xFFE5F5E9),
            borderRadius: BorderRadius.circular(14),
            border: Border.all(color: const Color(0xFFB9D8C2))),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          const Text('Não sabe o custo por unidade? Calcule aqui:',
              style: TextStyle(fontSize: 12.5, fontWeight: FontWeight.w800)),
          const SizedBox(height: 8),
          Row(children: [
            Expanded(
              child: _numberField(
                  'Gastou quanto no total?', rawTotal,
                  () => setState(() {}), 'Ex.: R\$ 500,00', null, 'R\$ '),
            ),
            const SizedBox(width: 8),
            Expanded(
              child: _numberField('Rende quantas unidades?', rawUnits,
                  () => setState(() {}), 'Ex.: 400'),
            ),
          ]),
          if (rawUnitCost != null) ...[
            Text(
                '${money.format(rawTotalValue!)} ÷ '
                '${_fmtQuantity(rawUnitsValue!)} unidades = '
                '${money.format(rawUnitCost)} por unidade',
                style: const TextStyle(
                    fontSize: 12.5,
                    fontWeight: FontWeight.w800,
                    color: Color(0xFF176B37))),
            const SizedBox(height: 8),
            FilledButton.icon(
              style: FilledButton.styleFrom(
                  minimumSize: const Size(0, 40),
                  padding: const EdgeInsets.symmetric(
                      horizontal: 12, vertical: 8),
                  textStyle: const TextStyle(
                      fontSize: 13, fontWeight: FontWeight.w700)),
              onPressed: () => setState(() {
                var text = rawUnitCost.toStringAsFixed(4);
                while (text.contains('.') && text.endsWith('0')) {
                  text = text.substring(0, text.length - 1);
                }
                if (text.endsWith('.')) {
                  text = text.substring(0, text.length - 1);
                }
                cost.text = text.replaceAll('.', ',');
              }),
              icon: const Icon(Icons.check, size: 18),
              label: Text(
                  'Usar ${money.format(rawUnitCost)} por unidade'),
            ),
            const SizedBox(height: 8),
          ] else
            const Padding(
              padding: EdgeInsets.only(bottom: 8),
              child: Text(
                  'Exemplo: gastou R\$ 500,00 de matéria-prima e rende '
                  '400 unidades, então cada unidade custa R\$ 1,25.',
                  style: TextStyle(fontSize: 11.5, color: Colors.black54)),
            ),
        ]),
      ),
      const SizedBox(height: 8),
      _numberField('Despesas por unidade', expenses, () => setState(() {}),
          'Ex.: R\$ 5,00',
          'Gastos que entram em cada unidade vendida, fora a '
              'matéria-prima. Ex.: gás, energia, água ou material de '
              'limpeza divididos pelas unidades.',
          'R\$ '),
      _sectionTitle('Custos detalhados (opcional)'),
      const Text('Preencha só o que tiver. Vazio vale zero.',
          style: TextStyle(fontSize: 12, color: Colors.black54)),
      const SizedBox(height: 8),
      _numberField('Mão de obra por unidade', laborCost,
          () => setState(() {}), 'Ex.: R\$ 2,00',
          'Tempo de quem faz, dividido pelas unidades produzidas.',
          'R\$ '),
      _numberField('Embalagem por unidade', packagingCost,
          () => setState(() {}), 'Ex.: R\$ 0,50',
          'Caixa, saco, pote, rótulo ou fita de cada unidade.', 'R\$ '),
      _numberField('Frete / entrega por unidade', freightCost,
          () => setState(() {}), 'Ex.: R\$ 1,00',
          'Transporte para comprar material ou entregar, dividido '
              'pelas unidades.',
          'R\$ '),
      _numberField('Outras despesas por unidade', otherCosts,
          () => setState(() {}), 'Ex.: R\$ 0,30',
          'Qualquer outro gasto de cada unidade que não entrou acima.',
          'R\$ '),
      _sectionTitle('Lucro e taxas da venda'),
      _numberField('Margem desejada', margin, () => setState(() {}),
          'Ex.: 30',
          'Parte do preço de venda que sobra de lucro para você. '
              'Margem de 30% quer dizer que, de cada R\$ 100 vendidos, '
              'R\$ 30 são lucro. Não é o mesmo que só aumentar o custo '
              'em 30%.',
          null, '%'),
      _numberField('Tributos estimados sobre venda', tax,
          () => setState(() {}), 'Ex.: 8',
          'Imposto que sai de cada venda, em % do preço. Confirme a '
              'alíquota com seu contador.',
          null, '%'),
      _numberField('Taxa de cartão (opcional)', cardFee,
          () => setState(() {}), 'Ex.: 3',
          'Taxa da maquininha ou do Pix parcelado, em % da venda.',
          null, '%'),
      _numberField('Comissão de marketplace / entrega (opcional)',
          commissionFee, () => setState(() {}), 'Ex.: 12',
          'Comissão do aplicativo ou da loja onde você vende, em % '
              'da venda.',
          null, '%'),
      _numberField('Outras taxas (opcional)', otherFees,
          () => setState(() {}), 'Ex.: 1',
          'Qualquer outra taxa em % que sai do preço de venda.',
          null, '%'),
      _numberField('Simular desconto (opcional)', discount,
          () => setState(() {}), 'Ex.: 10',
          'Desconto que você pensa em dar ao cliente, para ver se '
              'ainda sobra lucro.',
          null, '%'),
      const SizedBox(height: 8),
      if (problem != null)
        _pricingWarning(problem)
      else
        Container(
          padding: const EdgeInsets.all(14),
          decoration: BoxDecoration(
              color: const Color(0xFFE5F5E9),
              borderRadius: BorderRadius.circular(18)),
          child:
              Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            const Text('PREÇO DE VENDA SUGERIDO',
                style: TextStyle(
                    color: Color(0xFF176B37), fontWeight: FontWeight.bold)),
            const SizedBox(height: 6),
            Text(money.format(priceCents / 100),
                style: const TextStyle(
                    fontSize: 26,
                    fontWeight: FontWeight.bold,
                    color: Color(0xFF176B37))),
            const SizedBox(height: 8),
            const Text('De onde sai esse preço:',
                style: TextStyle(fontWeight: FontWeight.bold)),
            for (final p in costParts) _priceRow(p.$1, p.$2),
            _priceRow('Custo total por unidade', costsCents, bold: true),
            for (final p in feeParts)
              _priceRow('${p.$1} (${_pct(p.$2)} do preço)', p.$3),
            _priceRow(
                'Lucro que sobra para você (${_pct(profitFraction)} do preço)',
                profitCents,
                color: const Color(0xFF176B37)),
            const Divider(),
            _priceRow('Total = preço sugerido', priceCents, bold: true),
            const SizedBox(height: 12),
            const Text('Composição do preço',
                style: TextStyle(fontWeight: FontWeight.bold)),
            const SizedBox(height: 8),
            ClipRRect(
              borderRadius: BorderRadius.circular(8),
              child: Row(children: [
                Expanded(
                    flex: costsCents <= 0 ? 1 : costsCents,
                    child: Container(
                        height: 18, color: const Color(0xFF5B8DEF))),
                Expanded(
                    flex: feesCents <= 0 ? 1 : feesCents,
                    child: Container(
                        height: 18, color: const Color(0xFFF2A93B))),
                Expanded(
                    flex: profitCents <= 0 ? 1 : profitCents,
                    child: Container(
                        height: 18, color: const Color(0xFF176B37))),
              ]),
            ),
            legend('Custos', costsCents, const Color(0xFF5B8DEF)),
            legend('Taxas da venda', feesCents, const Color(0xFFF2A93B)),
            legend('Lucro', profitCents, const Color(0xFF176B37)),
            const SizedBox(height: 10),
            Text('Lucro por unidade: ${money.format(profitCents / 100)} '
                '(${_pct(profitFraction)} do preço). '
                'Markup sobre os custos: ${_pct(markup)}.'),
            const SizedBox(height: 6),
            Text(
                'Preço mínimo para não ter prejuízo: '
                '${money.format(minPrice)} (cobre custos e taxas, com '
                'lucro zero). Abaixo disso, você perde dinheiro em cada '
                'venda.'),
            const SizedBox(height: 6),
            Text(
                'Vendendo 10 unidades nesse preço, o lucro é '
                '${money.format(profitCents * 10 / 100)}; em 100 '
                'unidades, ${money.format(profitCents * 100 / 100)}.'),
            if (discRate > 0) ...[
              const SizedBox(height: 12),
              Container(
                width: double.infinity,
                padding: const EdgeInsets.all(14),
                decoration: BoxDecoration(
                    color: discProfit > 0
                        ? const Color(0xFFFFFFFF)
                        : const Color(0xFFFFEBEE),
                    borderRadius: BorderRadius.circular(14)),
                child: Text(
                  discProfit > 0
                      ? 'Com desconto de ${_pct(discRate)}, o preço fica '
                          '${money.format(discPrice)} e ainda sobram '
                          '${money.format(discProfit)} de lucro por '
                          'unidade. Desconto máximo sem prejuízo: '
                          '${_pct(maxDiscount)}.'
                      : 'Atenção: desconto de ${_pct(discRate)} deixa o '
                          'preço em ${money.format(discPrice)} e '
                          '${discProfit < 0 ? 'dá prejuízo de ${money.format(-discProfit)}' : 'zera o lucro'} '
                          'por unidade. Desconto máximo sem prejuízo: '
                          '${_pct(maxDiscount)}.',
                  style: TextStyle(
                      fontWeight: FontWeight.w600,
                      color: discProfit > 0
                          ? const Color(0xFF176B37)
                          : const Color(0xFFB71C1C)),
                ),
              ),
            ],
            const SizedBox(height: 14),
            FilledButton.icon(
              onPressed: saveAsProduct,
              icon: const Icon(Icons.inventory_2_outlined),
              label: const Text('Salvar como produto'),
            ),
            const SizedBox(height: 8),
            OutlinedButton.icon(
              onPressed: () =>
                  _shareTextDialog(context, 'Cálculo de preço', shareText()),
              icon: const Icon(Icons.share_outlined),
              label: const Text('Compartilhar cálculo'),
            ),
          ]),
        ),
    ]);
  }
'''
s, _pricing_count1150 = re.subn(
    r"  Widget _pricingSection\(\) \{.*?(?=\n  Widget _sectionTitle\()",
    lambda match: _pricing1150.strip('\n'),
    s, count=1, flags=re.S)
if _pricing_count1150 != 1:
    print("::error::Secao de precificacao nao localizada (1.15.0).", flush=True)
    raise SystemExit("Seção de precificação não localizada (1.15.0).")
for _needle1150 in ("Ver exemplo", "Gastou quanto no total?",
                    "Rende quantas unidades?", "por unidade",
                    "Ex.: R\\$ 50,00", "Custos detalhados (opcional)",
                    "Salvar como produto", "Compartilhar cálculo",
                    "Valor de cada um", "Escolher produto da lista"):
    if _needle1150 not in s:
        print(f"::error::Correcao nao localizada (1.15.0): {_needle1150}",
              flush=True)
        raise SystemExit(f"Correção não localizada (1.15.0): {_needle1150}")
if "TextEditingController(text: '50')" in s or \
        "TextEditingController(text: '30')" in s:
    print("::error::Campo pre-preenchido restou (1.15.0).", flush=True)
    raise SystemExit("Campo pré-preenchido restou (1.15.0).")
if "'1.14.0'" not in s:
    print("::error::Rótulo de versão não localizado (1.15.0).", flush=True)
    raise SystemExit("Rótulo de versão não localizado (1.15.0).")
s = s.replace("'1.14.0'", "'1.15.0'")
_pubspec_1150 = Path("pubspec.yaml")
_p1150 = _pubspec_1150.read_text()
if "version: 1.14.0+37" not in _p1150:
    print("::error::Versão do pubspec não localizada (1.15.0).", flush=True)
    raise SystemExit("Versão do pubspec não localizada (1.15.0).")
_pubspec_1150.write_text(
    _p1150.replace("version: 1.14.0+37", "version: 1.15.0+38", 1))
main.write_text(s)
print("Versão 1.15.0: fontes menores e telas compactas, precificação "
      "explicada com ajudante de matéria-prima e campos vazios com "
      "marca d'água e exemplo tocável.")

# --- 1.16.0: orçamentos com logo, texto no WhatsApp e PDF profissional ---
s = main.read_text()
def rep(old, new, count=1, label=""):
    global s
    found = s.count(old)
    if found < count:
        raise SystemExit(f"Trecho não localizado (1.16.0) {label}: {old[:90]!r} achou {found}")
    s = s.replace(old, new, count)

# Imports + dependências (PDF profissional e redução da logo)
rep("import 'package:file_picker/file_picker.dart';",
    "import 'package:file_picker/file_picker.dart';\n"
    "import 'dart:typed_data';\n"
    "import 'package:pdf/pdf.dart';\n"
    "import 'package:pdf/widgets.dart' as pw;\n"
    "import 'package:image/image.dart' as img;",
    label="imports")
pubspec = Path("pubspec.yaml")
p = pubspec.read_text()
if "pdf:" not in p:
    p = p.replace("dependencies:\n",
                  "dependencies:\n  pdf: ^3.11.1\n  image: ^4.3.0\n", 1)
if "version: 1.15.0+38" not in p:
    raise SystemExit("Versão do pubspec não localizada (1.16.0).")
pubspec.write_text(p.replace("version: 1.15.0+38", "version: 1.16.0+39", 1))
rep("const String _appVersionLabel = '1.15.0';",
    "const String _appVersionLabel = '1.16.0';", label="versão")
s = s.replace("'Fiado, vendas do dia e preço certo, grátis até 50 clientes.'",
              "'Fiado, vendas, orçamento e preço certo, grátis até 50 clientes.'")
s = s.replace("'controlar fiado, vendas do dia e preço dos produtos. '",
              "'controlar fiado, vendas, orçamentos em texto e PDF e preço dos produtos. '")

# AppStore: orçamentos, logo e contador
rep("  final List<Product> products = [];",
    "  final List<Product> products = [];\n  final List<Quote> quotes = [];",
    label="campo quotes")
rep("  String pixKey = '';",
    "  String pixKey = '';\n"
    "  String shopLogoBase64 = '';\n"
    "  int quoteCounter = 0;",
    label="campo logo")
rep("""    products.addAll(_decodeStored('products', Product.fromJson)
        .where((p) => p.name.trim().isNotEmpty && p.price > 0));""",
    """    products.addAll(_decodeStored('products', Product.fromJson)
        .where((p) => p.name.trim().isNotEmpty && p.price > 0));
    quotes.addAll(_decodeStored('quotes', Quote.fromJson)
        .where((q) => q.customerName.trim().isNotEmpty && q.items.isNotEmpty));""",
    label="load quotes")
rep("    pixKey = prefs!.getString('pixKey') ?? '';",
    "    pixKey = prefs!.getString('pixKey') ?? '';\n"
    "    shopLogoBase64 = prefs!.getString('shopLogoBase64') ?? '';\n"
    "    quoteCounter = prefs!.getInt('quoteCounter') ??\n"
    "        quotes.fold(0, (m, q) => q.number > m ? q.number : m);",
    label="load logo")
rep("  Future<void> save(\n      {bool allowEmpty = false, bool allowEmptyProducts = false}) {",
    "  Future<void> save(\n      {bool allowEmpty = false,\n"
    "      bool allowEmptyProducts = false,\n"
    "      bool allowEmptyQuotes = false}) {",
    label="save assinatura")
rep("""    final productsJson =
        jsonEncode(products.map((x) => x.toJson()).toList());""",
    """    final productsJson =
        jsonEncode(products.map((x) => x.toJson()).toList());
    final quotesJson = jsonEncode(quotes.map((x) => x.toJson()).toList());
    final logo = shopLogoBase64;
    final counter = quoteCounter;""",
    label="save quotes json")
rep("    final productsEmpty = products.isEmpty;",
    "    final productsEmpty = products.isEmpty;\n"
    "    final quotesEmpty = quotes.isEmpty;",
    label="save quotes empty")
rep("""      await writeList('products', productsJson, productsEmpty,
          allow: allowEmptyProducts);""",
    """      await writeList('products', productsJson, productsEmpty,
          allow: allowEmptyProducts);
      await writeList('quotes', quotesJson, quotesEmpty,
          allow: allowEmptyQuotes);""",
    label="save write quotes")
rep("      await p.setString('pixKey', pix);",
    """      await p.setString('pixKey', pix);
      if (logo.isEmpty) {
        await p.remove('shopLogoBase64');
      } else {
        await p.setString('shopLogoBase64', logo);
      }
      await p.setInt('quoteCounter', counter);""",
    label="save logo")

# Recuperar dados anteriores também volta orçamentos
rep("""    final prevProducts = _decodeStored('products_prev', Product.fromJson)
        .where((p) => p.name.trim().isNotEmpty && p.price > 0)
        .toList();""",
    """    final prevProducts = _decodeStored('products_prev', Product.fromJson)
        .where((p) => p.name.trim().isNotEmpty && p.price > 0)
        .toList();
    final prevQuotesRaw = prefs?.getString('quotes_prev');
    final prevQuotes = _decodeStored('quotes_prev', Quote.fromJson)
        .where((q) => q.customerName.trim().isNotEmpty && q.items.isNotEmpty)
        .toList();""",
    label="prev quotes")
rep("""    if (prevProductsRaw != null) {
      products
        ..clear()
        ..addAll(prevProducts);
    }
    save(allowEmpty: true);""",
    """    if (prevProductsRaw != null) {
      products
        ..clear()
        ..addAll(prevProducts);
    }
    if (prevQuotesRaw != null) {
      quotes
        ..clear()
        ..addAll(prevQuotes);
    }
    save(allowEmpty: true, allowEmptyQuotes: true);""",
    label="prev quotes aplicar")

# Navegação: aba Orçamentos entre Produtos e Preço (índices auditados:
# Preço 4->5, Gestão 5->6, avatar e atalhos do dashboard idem)
rep("        ProductsPage(store: widget.store),",
    "        ProductsPage(store: widget.store),\n"
    "        QuotesPage(store: widget.store),",
    label="página orçamentos")
rep("onOpenPricing: () => setState(() => index = 4)",
    "onOpenPricing: () => setState(() => index = 5)", label="índice preço")
rep("onPressed: () => setState(() => index = 5),",
    "onPressed: () => setState(() => index = 6),", label="índice gestão avatar")
s = s.replace("onNavigate(5)", "onNavigate(6)")
rep("fontSize: 11.5, fontWeight: FontWeight.w600",
    "fontSize: 10.5, fontWeight: FontWeight.w600", label="fonte abas")
rep("""            NavigationDestination(icon: Icon(Icons.inventory_2_outlined), selectedIcon: Icon(Icons.inventory_2), label: 'Produtos'),""",
    """            NavigationDestination(icon: Icon(Icons.inventory_2_outlined), selectedIcon: Icon(Icons.inventory_2), label: 'Produtos'),
            NavigationDestination(icon: Icon(Icons.request_quote_outlined), selectedIcon: Icon(Icons.request_quote), label: 'Orçamentos'),""",
    label="aba orçamentos")

# Gestão: foto/logo da empresa
logo_ui = """      _sectionTitle('Foto / logo da empresa'),
      const Text('Escolha a foto ou logo da sua empresa. Ela aparece no '
          'PDF profissional dos orçamentos, junto do nome do '
          'estabelecimento.'),
      const SizedBox(height: 10),
      if (_logoBytes(store) != null) ...[
        Align(
          alignment: Alignment.centerLeft,
          child: ClipRRect(
            borderRadius: BorderRadius.circular(12),
            child: Image.memory(_logoBytes(store)!,
                width: 92, height: 92, fit: BoxFit.contain),
          ),
        ),
        const SizedBox(height: 10),
      ],
      Row(children: [
        Expanded(child: FilledButton.icon(
          onPressed: () async {
            await _pickShopLogo(context, store);
            if (mounted) setState(() {});
          },
          icon: const Icon(Icons.image_outlined),
          label: Text(_logoBytes(store) == null
              ? 'Escolher foto/logo'
              : 'Trocar foto/logo'),
        )),
        if (_logoBytes(store) != null) ...[
          const SizedBox(width: 10),
          Expanded(child: OutlinedButton.icon(
            onPressed: () async {
              store.shopLogoBase64 = '';
              await store.save();
              if (mounted) setState(() {});
              if (context.mounted) {
                ScaffoldMessenger.of(context).showSnackBar(const SnackBar(
                    content: Text('Logo removida dos orçamentos.')));
              }
            },
            icon: const Icon(Icons.delete_outline, color: Colors.red),
            label: const Text('Remover logo'),
          )),
        ],
      ]),
      _sectionTitle('Orçamentos'),
      const Text('Monte orçamentos com itens, mão de obra, desconto e '
          'validade na aba Orçamentos, na barra de baixo. Envie para o '
          'cliente em texto no WhatsApp ou em PDF profissional com a '
          'sua logo, e quando aprovar, vire venda ou fiado sem digitar '
          'de novo.'),
"""
rep("      _sectionTitle('Cobrança'),", logo_ui + "      _sectionTitle('Cobrança'),",
    label="gestão logo")

# Backup: orçamentos + logo + contador; antigo sem os campos mantém os atuais
rep("  'products': store.products.map((p) => p.toJson()).toList(),",
    "  'products': store.products.map((p) => p.toJson()).toList(),\n"
    "  'quotes': store.quotes.map((q) => q.toJson()).toList(),\n"
    "  'shopLogoBase64': store.shopLogoBase64,\n"
    "  'quoteCounter': store.quoteCounter,",
    label="backup json")
rep("({int customers, int debts, int sales, int products}) _restoreBackup(",
    "({int customers, int debts, int sales, int products, int quotes}) "
    "_restoreBackup(",
    label="restore assinatura")
rep("""  if (decoded.containsKey('pixKey')) {
    store.pixKey = (decoded['pixKey'] ?? '').toString();
  }
  store.save(allowEmpty: true);""",
    """  if (decoded.containsKey('pixKey')) {
    store.pixKey = (decoded['pixKey'] ?? '').toString();
  }
  // Backup antigo, sem orçamentos/logo: mantém os atuais do aparelho,
  // igual à regra de produtos e Pix. Com os campos, substitui.
  final rawQuotes = decoded['quotes'];
  if (rawQuotes is List) {
    final restoredQuotes = rawQuotes
        .whereType<Map>()
        .map((x) => Quote.fromJson(Map<String, dynamic>.from(x)))
        .where((q) => q.customerName.trim().isNotEmpty && q.items.isNotEmpty)
        .toList();
    store.quotes
      ..clear()
      ..addAll(restoredQuotes);
  }
  if (decoded.containsKey('shopLogoBase64')) {
    store.shopLogoBase64 = (decoded['shopLogoBase64'] ?? '').toString();
  }
  final restoredCounter = (decoded['quoteCounter'] as num?)?.toInt();
  final maxNumber =
      store.quotes.fold(0, (m, q) => q.number > m ? q.number : m);
  store.quoteCounter = restoredCounter != null && restoredCounter > maxNumber
      ? restoredCounter
      : maxNumber;
  store.save(allowEmpty: true, allowEmptyQuotes: true);""",
    label="restore quotes")
rep("    products: store.products.length\n  );",
    "    products: store.products.length,\n"
    "    quotes: store.quotes.length\n  );",
    label="restore retorno")
rep("""    productsCount =
        decoded['products'] is List ? (decoded['products'] as List).length : null;""",
    """    productsCount =
        decoded['products'] is List ? (decoded['products'] as List).length : null;
    quotesCount =
        decoded['quotes'] is List ? (decoded['quotes'] as List).length : null;""",
    label="import quotes count")
rep("  int? productsCount;", "  int? productsCount;\n  int? quotesCount;",
    label="import quotes var")
rep("""        '${productsCount == null ? ' e não traz produtos (os atuais ficam)' : ' e $productsCount produto(s)'}.\\n\\n'""",
    """        '${productsCount == null ? ' e não traz produtos (os atuais ficam)' : ' e $productsCount produto(s)'}'
        '${quotesCount == null ? ' e não traz orçamentos (os atuais ficam)' : ' e $quotesCount orçamento(s)'}.\\n\\n'""",
    label="import texto")
rep("""      content: Text('Backup restaurado: ${summary.customers} cliente(s), ${summary.debts} fiado(s), ${summary.sales} venda(s) e ${summary.products} produto(s).')));""",
    """      content: Text('Backup restaurado: ${summary.customers} cliente(s), ${summary.debts} fiado(s), ${summary.sales} venda(s), ${summary.products} produto(s) e ${summary.quotes} orçamento(s).')));""",
    label="import resumo")

# Módulo de orçamentos no fim do arquivo
module = r'''

// ---------------------------------------------------------------------------
// Orçamentos (1.16.0): orçamento junto do fiado, com logo da empresa,
// envio em texto no WhatsApp e PDF profissional. Dados em lista própria
// ('quotes'), campos novos opcionais: backup antigo sem orçamentos/logo
// restaura sem apagar os atuais.
// ---------------------------------------------------------------------------

class Quote {
  Quote({
    required this.id,
    required this.number,
    required this.customerName,
    this.customerId,
    this.phone = '',
    required this.items,
    this.laborCost = 0,
    this.materialCost = 0,
    this.discount = 0,
    required this.createdAt,
    required this.validUntil,
    this.deadlineText = '',
    this.paymentText = '',
    this.notes = '',
    this.status = 'aguardando',
    this.convertedTo = '',
  });
  final String id;
  final int number;
  String customerName;
  String? customerId;
  String phone;
  List<DebtItem> items;
  double laborCost;
  double materialCost;
  double discount;
  DateTime createdAt;
  DateTime validUntil;
  String deadlineText;
  String paymentText;
  String notes;
  String status; // aguardando | aprovado | recusado | vencido
  String convertedTo; // '' | 'venda' | 'fiado'

  double get itemsTotal =>
      items.fold(0.0, (sum, item) => sum + item.subtotal);
  double get subtotal =>
      ((itemsTotal + laborCost + materialCost) * 100).round() / 100;
  double get total {
    final value = subtotal - discount;
    return value < 0 ? 0 : (value * 100).round() / 100;
  }

  String get displayStatus {
    if (status == 'aguardando' &&
        _dateOnly(validUntil).isBefore(_dateOnly(DateTime.now()))) {
      return 'vencido';
    }
    return status;
  }

  Map<String, dynamic> toJson() => {
        'id': id,
        'number': number,
        'customerName': customerName,
        'customerId': customerId,
        'phone': phone,
        'items': items.map((i) => i.toJson()).toList(),
        'laborCost': laborCost,
        'materialCost': materialCost,
        'discount': discount,
        'createdAt': createdAt.toIso8601String(),
        'validUntil': validUntil.toIso8601String(),
        'deadlineText': deadlineText,
        'paymentText': paymentText,
        'notes': notes,
        'status': status,
        'convertedTo': convertedTo,
      };

  factory Quote.fromJson(Map<String, dynamic> j) => Quote(
        id: (j['id'] ?? '').toString(),
        number: (j['number'] as num?)?.toInt() ?? 0,
        customerName: (j['customerName'] ?? '').toString(),
        customerId: j['customerId']?.toString(),
        phone: (j['phone'] ?? '').toString(),
        items: ((j['items'] as List?) ?? const [])
            .whereType<Map>()
            .map((x) => DebtItem.fromJson(Map<String, dynamic>.from(x)))
            .where((i) => i.quantity > 0 && i.unitPrice > 0)
            .toList(),
        laborCost: (j['laborCost'] as num?)?.toDouble() ?? 0,
        materialCost: (j['materialCost'] as num?)?.toDouble() ?? 0,
        discount: (j['discount'] as num?)?.toDouble() ?? 0,
        createdAt:
            DateTime.tryParse((j['createdAt'] ?? '').toString()) ??
                DateTime.now(),
        validUntil:
            DateTime.tryParse((j['validUntil'] ?? '').toString()) ??
                DateTime.now().add(const Duration(days: 7)),
        deadlineText: (j['deadlineText'] ?? '').toString(),
        paymentText: (j['paymentText'] ?? '').toString(),
        notes: (j['notes'] ?? '').toString(),
        status: const ['aguardando', 'aprovado', 'recusado', 'vencido']
                .contains(j['status'])
            ? j['status'].toString()
            : 'aguardando',
        convertedTo: (j['convertedTo'] ?? '').toString(),
      );
}

String _quoteStatusLabel(String status) => switch (status) {
      'aprovado' => 'Aprovado',
      'recusado' => 'Recusado',
      'vencido' => 'Vencido',
      _ => 'Aguardando',
    };

Color _quoteStatusColor(String status) => switch (status) {
      'aprovado' => const Color(0xFF0B7A3E),
      'recusado' => const Color(0xFFB71C1C),
      'vencido' => const Color(0xFFE65100),
      _ => const Color(0xFF1565C0),
    };

Uint8List? _logoBytes(AppStore store) {
  final raw = store.shopLogoBase64.trim();
  if (raw.isEmpty) return null;
  try {
    return base64Decode(raw);
  } catch (_) {
    return null;
  }
}

/// Texto do orçamento para WhatsApp/copiar: nome da empresa uma vez só,
/// um item por linha com a conta, subtotal/desconto/total reconciliando.
String _quoteText(AppStore store, Quote quote) {
  final buffer = StringBuffer();
  if (store.shopName.trim().isNotEmpty) {
    buffer.writeln('*${store.shopName.trim()}*');
  }
  buffer
    ..writeln('*Orçamento nº ${quote.number}*')
    ..writeln('Cliente: ${quote.customerName}')
    ..writeln('Data: ${dates.format(quote.createdAt)}')
    ..writeln('Validade: ${dates.format(quote.validUntil)}')
    ..writeln('');
  for (final item in quote.items) {
    final desc =
        item.description.trim().isEmpty ? 'Item' : item.description.trim();
    buffer.writeln('• ${_fmtQuantity(item.quantity)} x $desc '
        '(${_fmtQuantity(item.quantity)} x ${money.format(item.unitPrice)} '
        '= ${money.format(item.subtotal)})');
  }
  if (quote.laborCost > 0) {
    buffer.writeln('• Mão de obra — ${money.format(quote.laborCost)}');
  }
  if (quote.materialCost > 0) {
    buffer.writeln('• Material — ${money.format(quote.materialCost)}');
  }
  buffer.writeln('');
  if (quote.discount > 0) {
    buffer
      ..writeln('Subtotal: ${money.format(quote.subtotal)}')
      ..writeln('Desconto: -${money.format(quote.discount)}');
  }
  buffer.writeln('*Total: ${money.format(quote.total)}*');
  if (quote.deadlineText.trim().isNotEmpty) {
    buffer.writeln('Prazo: ${quote.deadlineText.trim()}');
  }
  if (quote.paymentText.trim().isNotEmpty) {
    buffer.writeln('Pagamento: ${quote.paymentText.trim()}');
  }
  if (store.pixKey.trim().isNotEmpty) {
    buffer.writeln('Pix para pagamento: ${store.pixKey.trim()}');
  }
  if (quote.notes.trim().isNotEmpty) {
    buffer.writeln('Observações: ${quote.notes.trim()}');
  }
  buffer.writeln('Qualquer dúvida, é só chamar. Obrigado!');
  return buffer.toString().trim();
}

String _pdfMoney(double value) =>
    money.format(value).replaceAll('\u00A0', ' ');

/// PDF profissional A4 do orçamento, com a logo da empresa quando houver.
Future<Uint8List> _quotePdfBytes(AppStore store, Quote quote) async {
  final doc = pw.Document();
  final logo = _logoBytes(store);
  pw.ImageProvider? logoImage;
  if (logo != null) {
    try {
      logoImage = pw.MemoryImage(logo);
    } catch (_) {
      logoImage = null;
    }
  }
  final green = PdfColor.fromInt(0xFF0B7A3E);
  final dark = PdfColor.fromInt(0xFF17301F);
  final muted = PdfColor.fromInt(0xFF5F6F63);
  final light = PdfColor.fromInt(0xFFE5F5E9);
  pw.Widget cell(String text,
          {bool bold = false, bool right = false, double size = 10}) =>
      pw.Padding(
        padding: const pw.EdgeInsets.symmetric(horizontal: 6, vertical: 5),
        child: pw.Text(text,
            textAlign: right ? pw.TextAlign.right : pw.TextAlign.left,
            style: pw.TextStyle(
                fontSize: size,
                fontWeight: bold ? pw.FontWeight.bold : pw.FontWeight.normal,
                color: dark)),
      );
  final rows = <pw.TableRow>[
    pw.TableRow(
      decoration: pw.BoxDecoration(color: green),
      children: [
        pw.Padding(
            padding: const pw.EdgeInsets.symmetric(horizontal: 6, vertical: 6),
            child: pw.Text('Item / serviço',
                style: pw.TextStyle(
                    color: PdfColors.white,
                    fontWeight: pw.FontWeight.bold,
                    fontSize: 10))),
        pw.Padding(
            padding: const pw.EdgeInsets.symmetric(horizontal: 6, vertical: 6),
            child: pw.Text('Qtd.',
                textAlign: pw.TextAlign.right,
                style: pw.TextStyle(
                    color: PdfColors.white,
                    fontWeight: pw.FontWeight.bold,
                    fontSize: 10))),
        pw.Padding(
            padding: const pw.EdgeInsets.symmetric(horizontal: 6, vertical: 6),
            child: pw.Text('Valor de cada um',
                textAlign: pw.TextAlign.right,
                style: pw.TextStyle(
                    color: PdfColors.white,
                    fontWeight: pw.FontWeight.bold,
                    fontSize: 10))),
        pw.Padding(
            padding: const pw.EdgeInsets.symmetric(horizontal: 6, vertical: 6),
            child: pw.Text('Total',
                textAlign: pw.TextAlign.right,
                style: pw.TextStyle(
                    color: PdfColors.white,
                    fontWeight: pw.FontWeight.bold,
                    fontSize: 10))),
      ],
    ),
    for (final item in quote.items)
      pw.TableRow(children: [
        cell(item.description.trim().isEmpty
            ? 'Item'
            : item.description.trim()),
        cell(_fmtQuantity(item.quantity), right: true),
        cell(_pdfMoney(item.unitPrice), right: true),
        cell(_pdfMoney(item.subtotal), right: true, bold: true),
      ]),
    if (quote.laborCost > 0)
      pw.TableRow(children: [
        cell('Mão de obra'),
        cell('1', right: true),
        cell(_pdfMoney(quote.laborCost), right: true),
        cell(_pdfMoney(quote.laborCost), right: true, bold: true),
      ]),
    if (quote.materialCost > 0)
      pw.TableRow(children: [
        cell('Material'),
        cell('1', right: true),
        cell(_pdfMoney(quote.materialCost), right: true),
        cell(_pdfMoney(quote.materialCost), right: true, bold: true),
      ]),
  ];
  doc.addPage(
    pw.MultiPage(
      pageFormat: PdfPageFormat.a4,
      margin: const pw.EdgeInsets.fromLTRB(42, 40, 42, 42),
      build: (context) => [
        pw.Row(crossAxisAlignment: pw.CrossAxisAlignment.center, children: [
          if (logoImage != null) ...[
            pw.Container(
              width: 74,
              height: 74,
              child: pw.Image(logoImage, fit: pw.BoxFit.contain),
            ),
            pw.SizedBox(width: 14),
          ],
          pw.Expanded(
            child: pw.Column(
                crossAxisAlignment: pw.CrossAxisAlignment.start,
                children: [
                  if (store.shopName.trim().isNotEmpty)
                    pw.Text(store.shopName.trim(),
                        style: pw.TextStyle(
                            fontSize: 20,
                            fontWeight: pw.FontWeight.bold,
                            color: dark)),
                  pw.Text('Orçamento nº ${quote.number}',
                      style: pw.TextStyle(
                          fontSize: 15,
                          fontWeight: pw.FontWeight.bold,
                          color: green)),
                  pw.Text(
                      'Data: ${dates.format(quote.createdAt)}   -   '
                      'Validade: ${dates.format(quote.validUntil)}',
                      style: pw.TextStyle(fontSize: 10, color: muted)),
                ]),
          ),
        ]),
        pw.SizedBox(height: 14),
        pw.Container(height: 2, color: green),
        pw.SizedBox(height: 14),
        pw.Text('Cliente: ${quote.customerName}',
            style: pw.TextStyle(
                fontSize: 12, fontWeight: pw.FontWeight.bold, color: dark)),
        if (quote.phone.trim().isNotEmpty)
          pw.Text('Telefone: ${quote.phone.trim()}',
              style: pw.TextStyle(fontSize: 10.5, color: muted)),
        pw.SizedBox(height: 14),
        pw.Table(
          border: pw.TableBorder.all(color: PdfColor.fromInt(0xFFC9D8CC)),
          columnWidths: const {
            0: pw.FlexColumnWidth(4),
            1: pw.FlexColumnWidth(1),
            2: pw.FlexColumnWidth(1.8),
            3: pw.FlexColumnWidth(1.8),
          },
          children: rows,
        ),
        pw.SizedBox(height: 12),
        pw.Align(
          alignment: pw.Alignment.centerRight,
          child: pw.Container(
            width: 240,
            padding: const pw.EdgeInsets.all(12),
            decoration: pw.BoxDecoration(
                color: light,
                borderRadius: pw.BorderRadius.circular(10)),
            child: pw.Column(children: [
              if (quote.discount > 0) ...[
                pw.Row(
                    mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
                    children: [
                      pw.Text('Subtotal',
                          style: pw.TextStyle(fontSize: 11, color: dark)),
                      pw.Text(_pdfMoney(quote.subtotal),
                          style: pw.TextStyle(fontSize: 11, color: dark)),
                    ]),
                pw.SizedBox(height: 4),
                pw.Row(
                    mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
                    children: [
                      pw.Text('Desconto',
                          style: pw.TextStyle(fontSize: 11, color: dark)),
                      pw.Text('-${_pdfMoney(quote.discount)}',
                          style: pw.TextStyle(fontSize: 11, color: dark)),
                    ]),
                pw.SizedBox(height: 6),
              ],
              pw.Row(
                  mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
                  children: [
                    pw.Text('TOTAL',
                        style: pw.TextStyle(
                            fontSize: 14,
                            fontWeight: pw.FontWeight.bold,
                            color: dark)),
                    pw.Text(_pdfMoney(quote.total),
                        style: pw.TextStyle(
                            fontSize: 15,
                            fontWeight: pw.FontWeight.bold,
                            color: green)),
                  ]),
            ]),
          ),
        ),
        pw.SizedBox(height: 16),
        if (quote.deadlineText.trim().isNotEmpty)
          pw.Text('Prazo: ${quote.deadlineText.trim()}',
              style: pw.TextStyle(fontSize: 11, color: dark)),
        if (quote.paymentText.trim().isNotEmpty)
          pw.Text('Pagamento: ${quote.paymentText.trim()}',
              style: pw.TextStyle(fontSize: 11, color: dark)),
        if (store.pixKey.trim().isNotEmpty)
          pw.Text('Pix para pagamento: ${store.pixKey.trim()}',
              style: pw.TextStyle(fontSize: 11, color: dark)),
        if (quote.notes.trim().isNotEmpty) ...[
          pw.SizedBox(height: 8),
          pw.Text('Observações: ${quote.notes.trim()}',
              style: pw.TextStyle(fontSize: 11, color: dark)),
        ],
        pw.SizedBox(height: 26),
        pw.Text('Obrigado pela preferência!',
            style: pw.TextStyle(fontSize: 11, color: muted)),
      ],
    ),
  );
  return doc.save();
}

Future<void> _shareQuotePdf(
    BuildContext context, AppStore store, Quote quote) async {
  try {
    final bytes = await _quotePdfBytes(store, quote);
    final name = 'orcamento-${quote.number}.pdf';
    await SharePlus.instance.share(ShareParams(
      files: [XFile.fromData(bytes, name: name, mimeType: 'application/pdf')],
      fileNameOverrides: [name],
      text: 'Orçamento nº ${quote.number} — ${money.format(quote.total)}',
      subject: 'Orçamento nº ${quote.number}',
    ));
  } catch (_) {
    if (context.mounted) {
      ScaffoldMessenger.of(context).showSnackBar(const SnackBar(
          content: Text(
              'Não foi possível gerar o PDF agora. Tente de novo ou envie como texto.')));
    }
  }
}

/// Escolher foto/logo da empresa na galeria, reduzir e guardar no app.
Future<void> _pickShopLogo(BuildContext context, AppStore store) async {
  final picked = await FilePicker.platform.pickFiles(
    type: FileType.image,
    withData: true,
  );
  if (picked == null || picked.files.isEmpty || !context.mounted) return;
  final bytes = picked.files.first.bytes;
  if (bytes == null) {
    ScaffoldMessenger.of(context).showSnackBar(const SnackBar(
        content: Text('Não foi possível ler a imagem escolhida.')));
    return;
  }
  try {
    final decoded = img.decodeImage(bytes);
    if (decoded == null) throw const FormatException('imagem inválida');
    final resized = decoded.width > 512 || decoded.height > 512
        ? img.copyResize(decoded,
            width: decoded.width >= decoded.height ? 512 : null,
            height: decoded.height > decoded.width ? 512 : null)
        : decoded;
    final jpg = img.encodeJpg(resized, quality: 82);
    store.shopLogoBase64 = base64Encode(jpg);
    await store.save();
    if (context.mounted) {
      ScaffoldMessenger.of(context).showSnackBar(const SnackBar(
          content: Text(
              'Logo salva. Ela entra no PDF dos orçamentos.')));
    }
  } catch (_) {
    if (context.mounted) {
      ScaffoldMessenger.of(context).showSnackBar(const SnackBar(
          content: Text(
              'Não consegui usar essa imagem. Escolha uma foto JPG ou PNG.')));
    }
  }
}

class QuotesPage extends StatefulWidget {
  const QuotesPage({super.key, required this.store});
  final AppStore store;
  @override
  State<QuotesPage> createState() => _QuotesPageState();
}

class _QuotesPageState extends State<QuotesPage> {
  final _search = TextEditingController();
  String _filter = 'todos';

  @override
  void dispose() {
    _search.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final store = widget.store;
    final query = _search.text.trim().toLowerCase();
    final visible = [...store.quotes]
      ..sort((a, b) => b.createdAt.compareTo(a.createdAt));
    final filtered = visible.where((q) {
      final statusOk = _filter == 'todos' || q.displayStatus == _filter;
      final queryOk = query.isEmpty ||
          q.customerName.toLowerCase().contains(query) ||
          q.number.toString().contains(query) ||
          q.items.any(
              (i) => i.description.toLowerCase().contains(query));
      return statusOk && queryOk;
    }).toList();
    return Column(children: [
      Padding(
        padding: const EdgeInsets.fromLTRB(12, 12, 12, 4),
        child: Row(children: [
          Expanded(
            child: TextField(
              controller: _search,
              onChanged: (_) => setState(() {}),
              decoration: InputDecoration(
                hintText: 'Buscar orçamento ou cliente',
                prefixIcon: const Icon(Icons.search),
                filled: true,
                fillColor: Colors.white,
                border: OutlineInputBorder(
                    borderRadius: BorderRadius.circular(12)),
              ),
            ),
          ),
          const SizedBox(width: 8),
          FilledButton.icon(
            onPressed: () async {
              await Navigator.of(context).push(MaterialPageRoute(
                  builder: (_) => QuoteFormPage(store: store)));
              if (mounted) setState(() {});
            },
            icon: const Icon(Icons.add),
            label: const Text('Novo orçamento'),
          ),
        ]),
      ),
      Padding(
        padding: const EdgeInsets.fromLTRB(12, 6, 12, 2),
        child: Align(
          alignment: Alignment.centerLeft,
          child: Wrap(spacing: 7, runSpacing: 7, children: [
            for (final entry in const [
              ('todos', 'Todos'),
              ('aguardando', 'Aguardando'),
              ('aprovado', 'Aprovados'),
              ('recusado', 'Recusados'),
              ('vencido', 'Vencidos'),
            ])
              ChoiceChip(
                label: Text(entry.$2),
                selected: _filter == entry.$1,
                showCheckmark: false,
                onSelected: (_) => setState(() => _filter = entry.$1),
              ),
          ]),
        ),
      ),
      Expanded(
        child: filtered.isEmpty
            ? Center(
                child: _emptyState(
                Icons.request_quote_outlined,
                store.quotes.isEmpty
                    ? 'Nenhum orçamento ainda'
                    : 'Nenhum orçamento aqui',
                store.quotes.isEmpty
                    ? 'Toque em Novo orçamento, monte os itens e envie '
                        'para o cliente em texto ou PDF com a sua logo.'
                    : 'Confira a busca ou o filtro escolhido.'))
            : ListView.builder(
                padding: const EdgeInsets.all(12),
                itemCount: filtered.length,
                itemBuilder: (_, i) {
                  final quote = filtered[i];
                  final color = _quoteStatusColor(quote.displayStatus);
                  return Card(
                    color: Colors.white,
                    child: ListTile(
                      leading: _softIconCircle(
                          Icons.request_quote_outlined, color,
                          radius: 20),
                      title: Text(
                          'Orçamento nº ${quote.number} • ${quote.customerName}',
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style:
                              const TextStyle(fontWeight: FontWeight.w700)),
                      subtitle: Text(
                          '${_quoteStatusLabel(quote.displayStatus)} • '
                          'validade ${dates.format(quote.validUntil)}'
                          '${quote.convertedTo.isEmpty ? '' : ' • virou ${quote.convertedTo}'}'),
                      trailing: Text(money.format(quote.total),
                          maxLines: 1,
                          softWrap: false,
                          style: const TextStyle(
                              fontSize: 15,
                              fontWeight: FontWeight.w800,
                              color: _brandDark)),
                      onTap: () async {
                        await Navigator.of(context).push(MaterialPageRoute(
                            builder: (_) => QuoteDetailPage(
                                store: store, quoteId: quote.id)));
                        if (mounted) setState(() {});
                      },
                    ),
                  );
                },
              ),
      ),
    ]);
  }
}

class QuoteFormPage extends StatefulWidget {
  const QuoteFormPage({super.key, required this.store, this.existing});
  final AppStore store;
  final Quote? existing;
  @override
  State<QuoteFormPage> createState() => _QuoteFormPageState();
}

class _QuoteFormPageState extends State<QuoteFormPage> {
  late final TextEditingController customerName;
  late final TextEditingController phone;
  late final TextEditingController labor;
  late final TextEditingController material;
  late final TextEditingController discount;
  late final TextEditingController deadline;
  late final TextEditingController payment;
  late final TextEditingController notes;
  late final List<_DebtItemDraft> drafts;
  String? customerId;
  String status = 'aguardando';
  late DateTime validUntil;
  String? error;

  String _fmtField(double value) =>
      value <= 0 ? '' : value.toStringAsFixed(2).replaceAll('.', ',');

  @override
  void initState() {
    super.initState();
    final q = widget.existing;
    customerName = TextEditingController(text: q?.customerName ?? '');
    phone = TextEditingController(text: q?.phone ?? '');
    labor = TextEditingController(text: _fmtField(q?.laborCost ?? 0));
    material = TextEditingController(text: _fmtField(q?.materialCost ?? 0));
    discount = TextEditingController(text: _fmtField(q?.discount ?? 0));
    deadline = TextEditingController(text: q?.deadlineText ?? '');
    payment = TextEditingController(text: q?.paymentText ?? '');
    notes = TextEditingController(text: q?.notes ?? '');
    customerId = q?.customerId;
    status = q?.status ?? 'aguardando';
    validUntil =
        q?.validUntil ?? DateTime.now().add(const Duration(days: 7));
    drafts = (q == null || q.items.isEmpty)
        ? [_DebtItemDraft()]
        : [
            for (final item in q.items)
              _DebtItemDraft(
                description: item.description,
                quantity: _fmtQuantity(item.quantity),
                unitPrice:
                    item.unitPrice.toStringAsFixed(2).replaceAll('.', ','),
              )
          ];
  }

  @override
  void dispose() {
    customerName.dispose();
    phone.dispose();
    labor.dispose();
    material.dispose();
    discount.dispose();
    deadline.dispose();
    payment.dispose();
    notes.dispose();
    for (final d in drafts) {
      d.dispose();
    }
    super.dispose();
  }

  double _optValue(TextEditingController c) =>
      c.text.trim().isEmpty ? 0 : (_parseMoneyInput(c.text) ?? -1);

  double get _subtotal =>
      _draftsTotal(drafts) +
      (_optValue(labor) < 0 ? 0 : _optValue(labor)) +
      (_optValue(material) < 0 ? 0 : _optValue(material));
  double get _total {
    final value = _subtotal - (_optValue(discount) < 0 ? 0 : _optValue(discount));
    return value < 0 ? 0 : value;
  }

  Future<void> _save() async {
    final store = widget.store;
    String? validation;
    if (customerName.text.trim().isEmpty) {
      validation = 'Informe o nome do cliente.';
    } else {
      validation = _draftsError(drafts);
    }
    if (validation == null) {
      for (final entry in [
        (labor, 'mão de obra'),
        (material, 'material'),
        (discount, 'desconto'),
      ]) {
        if (_optValue(entry.$1) < 0) {
          validation =
              'Confira o valor de ${entry.$2}: use só números, por exemplo 50,00.';
          break;
        }
      }
    }
    if (validation == null && _optValue(discount) > _subtotal) {
      validation = 'O desconto é maior que o subtotal. Confira os valores.';
    }
    if (validation != null) {
      setState(() => error = validation);
      return;
    }
    final items = _draftsToItems(drafts);
    Quote quote;
    final existing = widget.existing;
    if (existing == null) {
      store.quoteCounter += 1;
      quote = Quote(
        id: DateTime.now().microsecondsSinceEpoch.toString(),
        number: store.quoteCounter,
        customerName: customerName.text.trim(),
        customerId: customerId,
        phone: phone.text.trim(),
        items: items,
        laborCost: _optValue(labor),
        materialCost: _optValue(material),
        discount: _optValue(discount),
        createdAt: DateTime.now(),
        validUntil: validUntil,
        deadlineText: deadline.text.trim(),
        paymentText: payment.text.trim(),
        notes: notes.text.trim(),
        status: status,
      );
      store.quotes.add(quote);
    } else {
      quote = existing
        ..customerName = customerName.text.trim()
        ..customerId = customerId
        ..phone = phone.text.trim()
        ..items = items
        ..laborCost = _optValue(labor)
        ..materialCost = _optValue(material)
        ..discount = _optValue(discount)
        ..validUntil = validUntil
        ..deadlineText = deadline.text.trim()
        ..paymentText = payment.text.trim()
        ..notes = notes.text.trim()
        ..status = status;
    }
    await store.save();
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(
        content: Text(
            'Orçamento nº ${quote.number} salvo: ${money.format(quote.total)}.')));
    if (existing == null) {
      await Navigator.of(context).pushReplacement(MaterialPageRoute(
          builder: (_) =>
              QuoteDetailPage(store: store, quoteId: quote.id)));
    } else {
      Navigator.of(context).pop();
    }
  }

  Widget _moneyField(String label, TextEditingController controller,
          String hint, String helper) =>
      Padding(
        padding: const EdgeInsets.only(bottom: 9),
        child: TextField(
          controller: controller,
          keyboardType:
              const TextInputType.numberWithOptions(decimal: true),
          onChanged: (_) => setState(() => error = null),
          decoration: InputDecoration(
            isDense: true,
            labelText: label,
            hintText: hint,
            helperText: helper,
            helperMaxLines: 2,
            prefixText: 'R\$ ',
            border: const OutlineInputBorder(),
          ),
        ),
      );

  @override
  Widget build(BuildContext context) {
    final store = widget.store;
    return Scaffold(
      appBar: AppBar(
          title: Text(widget.existing == null
              ? 'Novo orçamento'
              : 'Editar orçamento nº ${widget.existing!.number}')),
      body: ListView(
        padding: const EdgeInsets.fromLTRB(14, 12, 14, 24),
        children: [
          if (store.customers.isNotEmpty) ...[
            DropdownButtonFormField<String>(
              value: store.customers.any((c) => c.id == customerId)
                  ? customerId
                  : null,
              isExpanded: true,
              decoration: const InputDecoration(
                labelText: 'Cliente cadastrado (opcional)',
                helperText:
                    'Escolha para preencher nome e telefone sozinho',
                border: OutlineInputBorder(),
              ),
              items: store.customers
                  .map((c) => DropdownMenuItem(
                      value: c.id,
                      child: Text(c.name, overflow: TextOverflow.ellipsis)))
                  .toList(),
              onChanged: (value) {
                if (value == null) return;
                final customer =
                    store.customers.firstWhere((c) => c.id == value);
                setState(() {
                  customerId = value;
                  customerName.text = customer.name;
                  phone.text = customer.phone;
                  error = null;
                });
              },
            ),
            const SizedBox(height: 10),
          ],
          TextField(
            controller: customerName,
            textCapitalization: TextCapitalization.words,
            onChanged: (_) => setState(() => error = null),
            decoration: const InputDecoration(
              labelText: 'Nome do cliente',
              hintText: 'Ex.: Maria Silva',
              border: OutlineInputBorder(),
            ),
          ),
          const SizedBox(height: 10),
          TextField(
            controller: phone,
            keyboardType: TextInputType.phone,
            decoration: const InputDecoration(
              labelText: 'Telefone / WhatsApp do cliente',
              hintText: 'Ex.: (41) 99999-0000',
              helperText: 'É para onde o orçamento vai no WhatsApp',
              border: OutlineInputBorder(),
            ),
          ),
          const SizedBox(height: 16),
          const Text('Itens / serviços',
              style: TextStyle(fontSize: 16, fontWeight: FontWeight.w800)),
          const SizedBox(height: 4),
          const Text(
              'Um item por linha: descrição, quantidade e valor de cada um. '
              'Ex.: 2 x instalação = 2 x R\$ 80,00.',
              style: TextStyle(fontSize: 12.5, color: _muted)),
          const SizedBox(height: 9),
          _debtItemsEditor(
            context: context,
            store: store,
            drafts: drafts,
            onChanged: () => setState(() => error = null),
            onAdd: () => setState(() {
              drafts.add(_DebtItemDraft());
              error = null;
            }),
            onRemove: (index) => setState(() {
              drafts.removeAt(index).dispose();
              error = null;
            }),
          ),
          const SizedBox(height: 14),
          _moneyField('Mão de obra (opcional)', labor, 'Ex.: 150,00',
              'Quanto você cobra pelo serviço, se for separado dos itens'),
          _moneyField('Material (opcional)', material, 'Ex.: 80,00',
              'Material que você vai comprar para o serviço, se houver'),
          _moneyField('Desconto (opcional)', discount, 'Ex.: 20,00',
              'Valor que sai do total, se você der desconto'),
          Container(
            width: double.infinity,
            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
            decoration: BoxDecoration(
              color: _brandLight,
              borderRadius: BorderRadius.circular(14),
              border: Border.all(color: const Color(0xFFB9D8C2)),
            ),
            child: Text(
              'Subtotal: ${money.format(_subtotal)}'
              '${_optValue(discount) > 0 ? ' • Desconto: -${money.format(_optValue(discount))}' : ''}'
              '\nTotal do orçamento: ${money.format(_total)}',
              style: const TextStyle(
                  fontSize: 14,
                  fontWeight: FontWeight.w800,
                  color: _brandDark),
            ),
          ),
          const SizedBox(height: 14),
          Row(children: [
            const Expanded(
                child: Text('Validade do orçamento:',
                    style: TextStyle(fontWeight: FontWeight.w700))),
            OutlinedButton.icon(
              onPressed: () async {
                final picked = await showDatePicker(
                  context: context,
                  initialDate: validUntil,
                  firstDate:
                      DateTime.now().subtract(const Duration(days: 365)),
                  lastDate: DateTime.now().add(const Duration(days: 3650)),
                );
                if (picked != null) setState(() => validUntil = picked);
              },
              icon: const Icon(Icons.calendar_month_outlined),
              label: Text(dates.format(validUntil)),
            ),
          ]),
          const SizedBox(height: 10),
          DropdownButtonFormField<String>(
            value: status,
            decoration: const InputDecoration(
              labelText: 'Situação do orçamento',
              border: OutlineInputBorder(),
            ),
            items: const [
              DropdownMenuItem(
                  value: 'aguardando', child: Text('Aguardando resposta')),
              DropdownMenuItem(value: 'aprovado', child: Text('Aprovado')),
              DropdownMenuItem(value: 'recusado', child: Text('Recusado')),
              DropdownMenuItem(value: 'vencido', child: Text('Vencido')),
            ],
            onChanged: (value) =>
                setState(() => status = value ?? 'aguardando'),
          ),
          const SizedBox(height: 10),
          TextField(
            controller: deadline,
            decoration: const InputDecoration(
              labelText: 'Prazo (opcional)',
              hintText: 'Ex.: entrego em 3 dias úteis',
              border: OutlineInputBorder(),
            ),
          ),
          const SizedBox(height: 10),
          TextField(
            controller: payment,
            decoration: const InputDecoration(
              labelText: 'Forma de pagamento (opcional)',
              hintText: 'Ex.: 50% de entrada e o resto na entrega',
              helperText: 'Sua chave Pix entra sozinha, se cadastrada',
              border: OutlineInputBorder(),
            ),
          ),
          const SizedBox(height: 10),
          TextField(
            controller: notes,
            maxLines: 3,
            decoration: const InputDecoration(
              labelText: 'Observações (opcional)',
              hintText: 'Ex.: garantia de 90 dias',
              border: OutlineInputBorder(),
            ),
          ),
          if (error != null) ...[
            const SizedBox(height: 12),
            Text(error!,
                style: const TextStyle(
                    color: Colors.red, fontWeight: FontWeight.w700)),
          ],
          const SizedBox(height: 16),
          FilledButton.icon(
            onPressed: _save,
            icon: const Icon(Icons.save),
            label: Text(widget.existing == null
                ? 'Salvar orçamento'
                : 'Salvar alterações'),
          ),
        ],
      ),
    );
  }
}

class QuoteDetailPage extends StatelessWidget {
  const QuoteDetailPage(
      {super.key, required this.store, required this.quoteId});
  final AppStore store;
  final String quoteId;

  Future<void> _convertToSale(BuildContext context, Quote quote) async {
    String? method;
    String? error;
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, set) => AlertDialog(
          title: const Text('Virar venda'),
          content: Column(mainAxisSize: MainAxisSize.min, children: [
            Text('Lançar ${money.format(quote.total)} como venda de hoje? '
                'Como recebeu?'),
            const SizedBox(height: 10),
            Align(
              alignment: Alignment.centerLeft,
              child: _methodChips(
                selected: method,
                onChanged: (value) => set(() {
                  method = value;
                  error = null;
                }),
              ),
            ),
            if (error != null) ...[
              const SizedBox(height: 8),
              Align(
                  alignment: Alignment.centerLeft,
                  child: Text(error!,
                      style: const TextStyle(color: Colors.red))),
            ],
          ]),
          actions: [
            TextButton(
                onPressed: () => Navigator.pop(ctx, false),
                child: const Text('Cancelar')),
            FilledButton(
                onPressed: () {
                  if (method == null) {
                    set(() => error = 'Escolha como recebeu.');
                    return;
                  }
                  Navigator.pop(ctx, true);
                },
                child: const Text('Lançar venda')),
          ],
        ),
      ),
    );
    if (ok != true || method == null) return;
    store.addSale(quote.total, DateTime.now(), method: method);
    quote
      ..status = 'aprovado'
      ..convertedTo = 'venda';
    await store.save();
    if (context.mounted) {
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(
          content: Text(
              'Venda de ${money.format(quote.total)} lançada. Veja na aba Vendas.')));
    }
  }

  Future<void> _convertToDebt(BuildContext context, Quote quote) async {
    var due = DateTime.now().add(const Duration(days: 7));
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, set) => AlertDialog(
          title: const Text('Virar fiado'),
          content: Column(mainAxisSize: MainAxisSize.min, children: [
            Text('Lançar ${money.format(quote.total)} no fiado de '
                '${quote.customerName}?'),
            const SizedBox(height: 8),
            Row(children: [
              const Text('Vencimento: '),
              TextButton(
                onPressed: () async {
                  final picked = await showDatePicker(
                    context: ctx,
                    initialDate: due,
                    firstDate:
                        DateTime.now().subtract(const Duration(days: 365)),
                    lastDate:
                        DateTime.now().add(const Duration(days: 3650)),
                  );
                  if (picked != null) set(() => due = picked);
                },
                child: Text(dates.format(due)),
              ),
            ]),
          ]),
          actions: [
            TextButton(
                onPressed: () => Navigator.pop(ctx, false),
                child: const Text('Cancelar')),
            FilledButton(
                onPressed: () => Navigator.pop(ctx, true),
                child: const Text('Lançar fiado')),
          ],
        ),
      ),
    );
    if (ok != true) return;
    var customerId = quote.customerId;
    if (customerId == null ||
        !store.customers.any((c) => c.id == customerId)) {
      final matches = store.customers.where((c) =>
          c.name.trim().toLowerCase() ==
          quote.customerName.trim().toLowerCase());
      if (matches.isNotEmpty) {
        customerId = matches.first.id;
      } else {
        store.addCustomer(quote.customerName, quote.phone);
        customerId = store.customers.last.id;
      }
      quote.customerId = customerId;
    }
    final items = quote.discount > 0
        ? [
            DebtItem(
                description: 'Orçamento nº ${quote.number}',
                quantity: 1,
                unitPrice: quote.total)
          ]
        : [
            ...quote.items,
            if (quote.laborCost > 0)
              DebtItem(
                  description: 'Mão de obra',
                  quantity: 1,
                  unitPrice: quote.laborCost),
            if (quote.materialCost > 0)
              DebtItem(
                  description: 'Material',
                  quantity: 1,
                  unitPrice: quote.materialCost),
          ];
    store.addDebt(
      customerId,
      'Orçamento nº ${quote.number}',
      quote.total,
      due,
      purchaseDate: DateTime.now(),
      items: items,
    );
    quote
      ..status = 'aprovado'
      ..convertedTo = 'fiado';
    await store.save();
    if (context.mounted) {
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(
          content: Text(
              'Fiado de ${money.format(quote.total)} lançado para ${quote.customerName}. Veja na aba Clientes.')));
    }
  }

  @override
  Widget build(BuildContext context) {
    return AnimatedBuilder(
      animation: store,
      builder: (context, _) {
        final matches = store.quotes.where((q) => q.id == quoteId);
        if (matches.isEmpty) {
          return Scaffold(
            appBar: AppBar(title: const Text('Orçamento')),
            body: const Center(child: Text('Orçamento não encontrado.')),
          );
        }
        final quote = matches.first;
        final logo = _logoBytes(store);
        final color = _quoteStatusColor(quote.displayStatus);
        return Scaffold(
          appBar: AppBar(title: Text('Orçamento nº ${quote.number}')),
          body: ListView(
            padding: const EdgeInsets.fromLTRB(14, 12, 14, 24),
            children: [
              Card(
                color: Colors.white,
                margin: EdgeInsets.zero,
                child: Padding(
                  padding: const EdgeInsets.all(14),
                  child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Row(children: [
                          if (logo != null) ...[
                            ClipRRect(
                              borderRadius: BorderRadius.circular(10),
                              child: Image.memory(logo,
                                  width: 54,
                                  height: 54,
                                  fit: BoxFit.contain),
                            ),
                            const SizedBox(width: 12),
                          ],
                          Expanded(
                            child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  if (store.shopName.trim().isNotEmpty)
                                    Text(store.shopName.trim(),
                                        style: const TextStyle(
                                            fontSize: 17,
                                            fontWeight: FontWeight.w800)),
                                  Text('Cliente: ${quote.customerName}',
                                      style: const TextStyle(
                                          fontWeight: FontWeight.w700)),
                                  Text(
                                      'Data: ${dates.format(quote.createdAt)} • '
                                      'Validade: ${dates.format(quote.validUntil)}',
                                      style: const TextStyle(
                                          fontSize: 12.5, color: _muted)),
                                ]),
                          ),
                          Chip(
                            label: Text(
                                _quoteStatusLabel(quote.displayStatus)),
                            backgroundColor: color.withOpacity(.14),
                            side: BorderSide(color: color.withOpacity(.5)),
                          ),
                        ]),
                        const Divider(height: 22),
                        for (final item in quote.items)
                          Padding(
                            padding: const EdgeInsets.symmetric(vertical: 3),
                            child: Row(children: [
                              Expanded(
                                  child: Text(
                                      '${_fmtQuantity(item.quantity)} x '
                                      '${item.description.trim().isEmpty ? 'Item' : item.description.trim()}')),
                              const SizedBox(width: 10),
                              Text(money.format(item.subtotal),
                                  style: const TextStyle(
                                      fontWeight: FontWeight.w700)),
                            ]),
                          ),
                        if (quote.laborCost > 0)
                          Padding(
                            padding: const EdgeInsets.symmetric(vertical: 3),
                            child: Row(children: [
                              const Expanded(child: Text('Mão de obra')),
                              Text(money.format(quote.laborCost),
                                  style: const TextStyle(
                                      fontWeight: FontWeight.w700)),
                            ]),
                          ),
                        if (quote.materialCost > 0)
                          Padding(
                            padding: const EdgeInsets.symmetric(vertical: 3),
                            child: Row(children: [
                              const Expanded(child: Text('Material')),
                              Text(money.format(quote.materialCost),
                                  style: const TextStyle(
                                      fontWeight: FontWeight.w700)),
                            ]),
                          ),
                        const Divider(height: 22),
                        if (quote.discount > 0) ...[
                          Row(children: [
                            const Expanded(child: Text('Subtotal')),
                            Text(money.format(quote.subtotal)),
                          ]),
                          Row(children: [
                            const Expanded(child: Text('Desconto')),
                            Text('-${money.format(quote.discount)}'),
                          ]),
                          const SizedBox(height: 4),
                        ],
                        Row(children: [
                          const Expanded(
                              child: Text('Total',
                                  style: TextStyle(
                                      fontSize: 16,
                                      fontWeight: FontWeight.w800))),
                          Text(money.format(quote.total),
                              style: const TextStyle(
                                  fontSize: 18,
                                  fontWeight: FontWeight.w900,
                                  color: _brandDark)),
                        ]),
                        if (quote.deadlineText.trim().isNotEmpty)
                          Padding(
                            padding: const EdgeInsets.only(top: 8),
                            child: Text('Prazo: ${quote.deadlineText.trim()}'),
                          ),
                        if (quote.paymentText.trim().isNotEmpty)
                          Text('Pagamento: ${quote.paymentText.trim()}'),
                        if (quote.notes.trim().isNotEmpty)
                          Text('Observações: ${quote.notes.trim()}'),
                        if (quote.convertedTo.isNotEmpty)
                          Padding(
                            padding: const EdgeInsets.only(top: 8),
                            child: Text(
                                'Este orçamento já virou ${quote.convertedTo}.',
                                style: const TextStyle(
                                    fontWeight: FontWeight.w700,
                                    color: _brandDark)),
                          ),
                      ]),
                ),
              ),
              const SizedBox(height: 14),
              const Text('Situação',
                  style:
                      TextStyle(fontSize: 15, fontWeight: FontWeight.w800)),
              const SizedBox(height: 7),
              Wrap(spacing: 7, runSpacing: 7, children: [
                for (final status in const [
                  'aguardando',
                  'aprovado',
                  'recusado',
                  'vencido'
                ])
                  ChoiceChip(
                    label: Text(_quoteStatusLabel(status)),
                    selected: quote.status == status,
                    showCheckmark: false,
                    onSelected: (_) async {
                      quote.status = status;
                      await store.save();
                    },
                  ),
              ]),
              const SizedBox(height: 16),
              FilledButton.icon(
                onPressed: () => _openWhatsApp(
                    context, quote.phone, _quoteText(store, quote)),
                icon: const Icon(Icons.chat),
                label: const Text('Enviar texto no WhatsApp'),
              ),
              const SizedBox(height: 9),
              FilledButton.icon(
                onPressed: () => _shareQuotePdf(context, store, quote),
                icon: const Icon(Icons.picture_as_pdf_outlined),
                label: const Text('Gerar/compartilhar PDF'),
              ),
              const SizedBox(height: 9),
              OutlinedButton.icon(
                onPressed: () async {
                  await Clipboard.setData(
                      ClipboardData(text: _quoteText(store, quote)));
                  if (context.mounted) {
                    ScaffoldMessenger.of(context).showSnackBar(
                        const SnackBar(
                            content: Text('Texto do orçamento copiado.')));
                  }
                },
                icon: const Icon(Icons.copy),
                label: const Text('Copiar texto'),
              ),
              const SizedBox(height: 16),
              const Text('Quando o cliente aprovar',
                  style:
                      TextStyle(fontSize: 15, fontWeight: FontWeight.w800)),
              const SizedBox(height: 7),
              Row(children: [
                Expanded(
                  child: OutlinedButton.icon(
                    onPressed: quote.convertedTo.isEmpty
                        ? () => _convertToSale(context, quote)
                        : null,
                    icon: const Icon(Icons.point_of_sale_outlined),
                    label: const Text('Virar venda'),
                  ),
                ),
                const SizedBox(width: 9),
                Expanded(
                  child: OutlinedButton.icon(
                    onPressed: quote.convertedTo.isEmpty
                        ? () => _convertToDebt(context, quote)
                        : null,
                    icon: const Icon(Icons.receipt_long_outlined),
                    label: const Text('Virar fiado'),
                  ),
                ),
              ]),
              const SizedBox(height: 16),
              Row(children: [
                Expanded(
                  child: OutlinedButton.icon(
                    onPressed: () async {
                      await Navigator.of(context).push(MaterialPageRoute(
                          builder: (_) => QuoteFormPage(
                              store: store, existing: quote)));
                    },
                    icon: const Icon(Icons.edit_outlined),
                    label: const Text('Editar orçamento'),
                  ),
                ),
                const SizedBox(width: 9),
                Expanded(
                  child: OutlinedButton.icon(
                    onPressed: () async {
                      final ok = await showDialog<bool>(
                        context: context,
                        builder: (ctx) => AlertDialog(
                          title: const Text('Excluir orçamento?'),
                          content: Text(
                              'Excluir o orçamento nº ${quote.number} de '
                              '${quote.customerName}? Vendas e fiados já '
                              'lançados a partir dele não mudam.'),
                          actions: [
                            TextButton(
                                onPressed: () => Navigator.pop(ctx, false),
                                child: const Text('Cancelar')),
                            FilledButton(
                                onPressed: () => Navigator.pop(ctx, true),
                                child: const Text('Excluir')),
                          ],
                        ),
                      );
                      if (ok != true) return;
                      store.quotes.removeWhere((q) => q.id == quote.id);
                      await store.save(allowEmptyQuotes: true);
                      if (context.mounted) Navigator.of(context).pop();
                    },
                    icon: const Icon(Icons.delete_outline, color: Colors.red),
                    label: const Text('Excluir orçamento'),
                  ),
                ),
              ]),
            ],
          ),
        );
      },
    );
  }
}

// Acesso para testes automatizados das contas/texto/PDF/backup.
String quoteTextForTest(AppStore store, Quote quote) =>
    _quoteText(store, quote);
Future<Uint8List> quotePdfForTest(AppStore store, Quote quote) =>
    _quotePdfBytes(store, quote);
String backupJsonForTest(AppStore store) => _backupJson(store);
int restoreBackupQuotesForTest(AppStore store, String content) =>
    _restoreBackup(store, content).quotes;
double? parseMoneyForTest(String raw) => _parseMoneyInput(raw);

'''
if "class QuotesPage" not in s:
    s = s.rstrip() + "\n\n" + module

for needle in ("Orçamentos", "Novo orçamento", "Enviar texto no WhatsApp",
               "Gerar/compartilhar PDF", "Copiar texto",
               "Escolher foto/logo", "Virar venda", "Virar fiado",
               "grátis até 50 clientes"):
    if needle not in s:
        raise SystemExit(f"Correção não localizada (1.16.0): {needle}")

main.write_text(s)
print("Versão 1.16.0: orçamentos com logo da empresa, envio em texto "
      "no WhatsApp, PDF profissional e conversão em venda/fiado.")

# --- 1.16.1: novo nome escolhido pelo Adriano: Meu Comércio ---
# Package, assinatura, repo/release e dados não mudam: só o nome exibido.
s = main.read_text()
s = s.replace("Fiado Livre", "Meu Comércio")
s = s.replace(
    "'Fiado, vendas, orçamento e preço certo, grátis até 50 clientes.'",
    "'Fiado, vendas, orçamentos e preço certo, grátis até 50 clientes.'")
s = s.replace(
    "'Oi! Estou usando o app Meu Comércio para '",
    "'Oi! Estou usando o app Meu Comércio (antes Fiado Livre) para '")
if "'1.16.0'" not in s:
    print("::error::Rótulo de versão não localizado (1.16.1).", flush=True)
    raise SystemExit("Rótulo de versão não localizado (1.16.1).")
s = s.replace("'1.16.0'", "'1.16.1'")
for _needle1161 in ("Meu Comércio", "antes Fiado Livre", "Orçamentos",
                    "grátis até 50 clientes"):
    if _needle1161 not in s:
        print(f"::error::Correção não localizada (1.16.1): {_needle1161}",
              flush=True)
        raise SystemExit(f"Correção não localizada (1.16.1): {_needle1161}")
_pubspec_1161 = Path("pubspec.yaml")
_p1161 = _pubspec_1161.read_text()
if "version: 1.16.0+39" not in _p1161:
    print("::error::Versão do pubspec não localizada (1.16.1).", flush=True)
    raise SystemExit("Versão do pubspec não localizada (1.16.1).")
_pubspec_1161.write_text(
    _p1161.replace("version: 1.16.0+39", "version: 1.16.1+40", 1))
main.write_text(s)
print("Versão 1.16.1: Fiado Livre agora é Meu Comércio (nome do app, "
      "textos e compartilhamento; dados e assinatura preservados).")

# Rótulo do ícone no Android: o script roda antes do flutter create e o
# manifest gravado aqui é preservado por ele (conferido localmente).
_manifest_dir = Path("android/app/src/main")
_manifest_dir.mkdir(parents=True, exist_ok=True)
(_manifest_dir / "AndroidManifest.xml").write_text(
    '<manifest xmlns:android="http://schemas.android.com/apk/res/android">\n'
    '    <application android:label="Meu Comércio" '
    'android:name="${applicationName}" '
    'android:icon="@mipmap/ic_launcher">\n'
    '        <activity android:name=".MainActivity" '
    'android:exported="true" android:launchMode="singleTop" '
    'android:taskAffinity="" android:theme="@style/LaunchTheme" '
    'android:configChanges="orientation|keyboardHidden|keyboard|'
    'screenSize|smallestScreenSize|locale|layoutDirection|fontScale|'
    'screenLayout|density|uiMode" android:hardwareAccelerated="true" '
    'android:windowSoftInputMode="adjustResize">\n'
    '            <meta-data '
    'android:name="io.flutter.embedding.android.NormalTheme" '
    'android:resource="@style/NormalTheme" />\n'
    '            <intent-filter>\n'
    '                <action android:name="android.intent.action.MAIN"/>\n'
    '                <category '
    'android:name="android.intent.category.LAUNCHER"/>\n'
    '            </intent-filter>\n'
    '        </activity>\n'
    '        <meta-data android:name="flutterEmbedding" '
    'android:value="2" />\n'
    '    </application>\n'
    '    <queries><intent>'
    '<action android:name="android.intent.action.PROCESS_TEXT"/>'
    '<data android:mimeType="text/plain"/></intent></queries>\n'
    '</manifest>\n')
print("Rótulo do ícone Android: Meu Comércio.")

# --- 1.16.2: legenda de busca pedida pelo Adriano ---
# Nome: Meu Comércio. Legenda: precificação, orçamento, controle de
# fiado e controle de vendas.
s = main.read_text()
s = s.replace(
    "'Fiado, vendas, orçamentos e preço certo, grátis até 50 clientes.'",
    "'Precificação, orçamento, controle de fiado e vendas. "
    "Grátis até 50 clientes.'")
if "'1.16.1'" not in s:
    print("::error::Rótulo de versão não localizado (1.16.2).", flush=True)
    raise SystemExit("Rótulo de versão não localizado (1.16.2).")
s = s.replace("'1.16.1'", "'1.16.2'")
for _needle1162 in ("Meu Comércio",
                    "Precificação, orçamento, controle de fiado e vendas",
                    "Grátis até 50 clientes"):
    if _needle1162 not in s:
        print(f"::error::Correção não localizada (1.16.2): {_needle1162}",
              flush=True)
        raise SystemExit(f"Correção não localizada (1.16.2): {_needle1162}")
_pubspec_1162 = Path("pubspec.yaml")
_p1162 = _pubspec_1162.read_text()
if "version: 1.16.1+40" not in _p1162:
    print("::error::Versão do pubspec não localizada (1.16.2).", flush=True)
    raise SystemExit("Versão do pubspec não localizada (1.16.2).")
_pubspec_1162.write_text(
    _p1162.replace("version: 1.16.1+40", "version: 1.16.2+41", 1))
main.write_text(s)
print("Versão 1.16.2: legenda Precificação, orçamento, controle de "
      "fiado e vendas. Grátis até 50 clientes.")


# --- 1.16.3: campo da logo impossível de não achar ---
# Adriano, ao receber a 1.16.2: "Nao veio campo da pessoa colocar logo
# da empresa". O campo existia, mas ficava depois do card alto
# "Estabelecimento e Pix", abaixo da dobra da Gestão. Agora: card
# "Logo da empresa" como primeiro item da Gestão, com prévia/espaço
# vazio e botões rotulados, e atalho "Logo da empresa" no topo da aba
# Orçamentos abrindo o mesmo lugar. Dados/backup/package inalterados.
s = main.read_text()

def _rep163(old, new, label):
    global s
    if old not in s:
        print(f"::error::Trecho não localizado (1.16.3): {label}", flush=True)
        raise SystemExit(f"Trecho não localizado (1.16.3): {label}")
    s = s.replace(old, new, 1)

# Tira a seção antiga da logo (depois do card do Pix); a explicação de
# Orçamentos continua antes de Cobrança.
_logo_old_start = s.find("      _sectionTitle('Foto / logo da empresa'),")
_logo_old_end = s.find("      _sectionTitle('Cobrança'),", _logo_old_start)
if _logo_old_start < 0 or _logo_old_end < 0:
    print("::error::Seção antiga da logo não localizada (1.16.3).", flush=True)
    raise SystemExit("Seção antiga da logo não localizada (1.16.3).")
_orcamentos_texto163 = """      _sectionTitle('Orçamentos'),
      const Text('Monte orçamentos com itens, mão de obra, desconto e '
          'validade na aba Orçamentos, na barra de baixo. Envie para o '
          'cliente em texto no WhatsApp ou em PDF profissional com a '
          'sua logo, e quando aprovar, vire venda ou fiado sem digitar '
          'de novo.'),
"""
s = s[:_logo_old_start] + _orcamentos_texto163 + s[_logo_old_end:]

# Card da logo como primeiro item da Gestão, antes do card
# "Estabelecimento e Pix".
_logo_card163 = r'''      Card(
        color: Colors.white,
        margin: EdgeInsets.zero,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(16),
          side: const BorderSide(color: Color(0xFF138442), width: 1.4),
        ),
        child: Padding(
          padding: const EdgeInsets.all(14),
          child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Row(children: [
                  Icon(Icons.image_outlined, color: Color(0xFF176B37)),
                  SizedBox(width: 8),
                  Text('Logo da empresa',
                      style: TextStyle(
                          fontSize: 19, fontWeight: FontWeight.bold)),
                ]),
                const SizedBox(height: 6),
                const Text('Coloque aqui a foto ou logo da sua empresa. '
                    'Ela aparece no PDF profissional dos orçamentos, '
                    'junto do nome do estabelecimento.'),
                const SizedBox(height: 12),
                Row(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Container(
                        width: 92,
                        height: 92,
                        decoration: BoxDecoration(
                          color: const Color(0xFFE5F5E9),
                          borderRadius: BorderRadius.circular(12),
                          border:
                              Border.all(color: const Color(0xFF9CCC9C)),
                        ),
                        child: _logoBytes(store) == null
                            ? const Column(
                                mainAxisAlignment: MainAxisAlignment.center,
                                children: [
                                  Icon(Icons.image_outlined,
                                      color: Color(0xFF176B37)),
                                  SizedBox(height: 4),
                                  Text('Sem logo\nainda',
                                      textAlign: TextAlign.center,
                                      style: TextStyle(fontSize: 12)),
                                ],
                              )
                            : ClipRRect(
                                borderRadius: BorderRadius.circular(12),
                                child: Image.memory(_logoBytes(store)!,
                                    fit: BoxFit.contain),
                              ),
                      ),
                      const SizedBox(width: 12),
                      Expanded(
                        child: Column(
                            crossAxisAlignment: CrossAxisAlignment.stretch,
                            children: [
                              FilledButton.icon(
                                onPressed: () async {
                                  await _pickShopLogo(context, store);
                                  if (mounted) setState(() {});
                                },
                                icon:
                                    const Icon(Icons.photo_library_outlined),
                                label: Text(_logoBytes(store) == null
                                    ? 'Escolher foto/logo'
                                    : 'Trocar logo'),
                              ),
                              if (_logoBytes(store) != null) ...[
                                const SizedBox(height: 8),
                                OutlinedButton.icon(
                                  onPressed: () async {
                                    store.shopLogoBase64 = '';
                                    await store.save();
                                    if (mounted) setState(() {});
                                    if (context.mounted) {
                                      ScaffoldMessenger.of(context)
                                          .showSnackBar(const SnackBar(
                                              content: Text(
                                                  'Logo removida dos orçamentos.')));
                                    }
                                  },
                                  icon: const Icon(Icons.delete_outline,
                                      color: Colors.red),
                                  label: const Text('Remover logo'),
                                ),
                              ],
                            ]),
                      ),
                    ]),
              ]),
        ),
      ),
      const SizedBox(height: 14),
'''
_pix_anchor163 = s.find("Text('Estabelecimento e Pix'")
_pix_card_start163 = s.rfind("      Card(", 0, _pix_anchor163)
if _pix_anchor163 < 0 or _pix_card_start163 < 0:
    print("::error::Card Estabelecimento e Pix não localizado (1.16.3).",
          flush=True)
    raise SystemExit("Card Estabelecimento e Pix não localizado (1.16.3).")
s = s[:_pix_card_start163] + _logo_card163 + s[_pix_card_start163:]

# Mesmo lugar, aberto pelo atalho da aba Orçamentos.
_logo_dialog163 = r'''
/// Colocar/trocar/remover a logo da empresa (atalho da aba Orçamentos;
/// o mesmo card fica no topo da Gestão).
Future<void> _showLogoDialog(BuildContext context, AppStore store) async {
  await showDialog<void>(
    context: context,
    builder: (dialogContext) {
      return StatefulBuilder(
        builder: (context, setDialogState) {
          final logo = _logoBytes(store);
          return AlertDialog(
            title: const Text('Logo da empresa'),
            content: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  const Text('Coloque aqui a foto ou logo da sua '
                      'empresa. Ela aparece no PDF profissional dos '
                      'orçamentos.'),
                  const SizedBox(height: 12),
                  Container(
                    height: 110,
                    decoration: BoxDecoration(
                      color: const Color(0xFFE5F5E9),
                      borderRadius: BorderRadius.circular(12),
                      border: Border.all(color: const Color(0xFF9CCC9C)),
                    ),
                    child: logo == null
                        ? const Center(child: Text('Sem logo ainda'))
                        : ClipRRect(
                            borderRadius: BorderRadius.circular(12),
                            child: Image.memory(logo, fit: BoxFit.contain),
                          ),
                  ),
                  const SizedBox(height: 12),
                  FilledButton.icon(
                    onPressed: () async {
                      await _pickShopLogo(context, store);
                      setDialogState(() {});
                    },
                    icon: const Icon(Icons.photo_library_outlined),
                    label: Text(logo == null
                        ? 'Escolher foto/logo'
                        : 'Trocar logo'),
                  ),
                  if (logo != null) ...[
                    const SizedBox(height: 8),
                    OutlinedButton.icon(
                      onPressed: () async {
                        store.shopLogoBase64 = '';
                        await store.save();
                        setDialogState(() {});
                      },
                      icon: const Icon(Icons.delete_outline,
                          color: Colors.red),
                      label: const Text('Remover logo'),
                    ),
                  ],
                ]),
            actions: [
              TextButton(
                onPressed: () => Navigator.pop(dialogContext),
                child: const Text('Fechar'),
              ),
            ],
          );
        },
      );
    },
  );
}

'''
_rep163("class QuotesPage extends StatefulWidget {",
        _logo_dialog163 + "class QuotesPage extends StatefulWidget {",
        "diálogo da logo")

# Atalho visível no topo da aba Orçamentos, antes dos filtros.
_logo_shortcut163 = r'''      Padding(
        padding: const EdgeInsets.fromLTRB(12, 6, 12, 2),
        child: SizedBox(
          width: double.infinity,
          child: OutlinedButton.icon(
            onPressed: () async {
              await _showLogoDialog(context, store);
              if (mounted) setState(() {});
            },
            icon: const Icon(Icons.image_outlined),
            label: Text(_logoBytes(store) == null
                ? 'Logo da empresa'
                : 'Logo da empresa — trocar ou remover'),
          ),
        ),
      ),
'''
_rep163("      Padding(\n        padding: const EdgeInsets.fromLTRB(12, 6, 12, 2),",
        _logo_shortcut163 +
        "      Padding(\n        padding: const EdgeInsets.fromLTRB(12, 6, 12, 2),",
        "atalho da logo em Orçamentos")

for _needle163 in ("Logo da empresa", "Escolher foto/logo", "Trocar logo",
                   "Remover logo", "Sem logo"):
    if _needle163 not in s:
        print(f"::error::Correção não localizada (1.16.3): {_needle163}",
              flush=True)
        raise SystemExit(f"Correção não localizada (1.16.3): {_needle163}")
if "Foto / logo da empresa" in s or "Trocar foto/logo" in s:
    print("::error::Seção antiga da logo ainda presente (1.16.3).",
          flush=True)
    raise SystemExit("Seção antiga da logo ainda presente (1.16.3).")

if "'1.16.2'" not in s:
    print("::error::Rótulo de versão não localizado (1.16.3).", flush=True)
    raise SystemExit("Rótulo de versão não localizado (1.16.3).")
s = s.replace("'1.16.2'", "'1.16.3'")
_pubspec_1163 = Path("pubspec.yaml")
_p1163 = _pubspec_1163.read_text()
if "version: 1.16.2+41" not in _p1163:
    print("::error::Versão do pubspec não localizada (1.16.3).", flush=True)
    raise SystemExit("Versão do pubspec não localizada (1.16.3).")
_pubspec_1163.write_text(
    _p1163.replace("version: 1.16.2+41", "version: 1.16.3+42", 1))
main.write_text(s)
print("Versão 1.16.3: card Logo da empresa no topo da Gestão e atalho "
      "na aba Orçamentos, com Escolher foto/logo, Trocar logo e "
      "Remover logo.")


# --- 1.16.4: PDF do orçamento no modelo que o Adriano enviou ---
# Referência de estrutura/layout (modelo_orcamento_cleanup.pdf, "Apenas
# modelo para ter uma ideia"), sem copiar marca/logo/nome do modelo:
# cabeçalho com logo da empresa e título ORÇAMENTO, nº e data; DADOS DO
# CLIENTE (cliente, telefone, endereço, cidade); ITENS DO ORÇAMENTO em
# tabela Item | Descrição | Qtd. | Valor unit. | Total; Subtotal,
# Desconto e VALOR TOTAL em destaque; CONDIÇÕES DO ORÇAMENTO (forma de
# pagamento, Pix, validade, prazo de entrega, frete); OBSERVAÇÕES;
# fechamento "Agradecemos pela preferência!". Campos novos opcionais
# endereço/cidade/frete, backward compatible com dados e backup antigos.
s = main.read_text()

def _rep164(old, new, label):
    global s
    if old not in s:
        print(f"::error::Trecho não localizado (1.16.4): {label}", flush=True)
        raise SystemExit(f"Trecho não localizado (1.16.4): {label}")
    s = s.replace(old, new, 1)

# Quote: endereço, cidade e frete opcionais
_rep164("    this.phone = '',\n    required this.items,",
        "    this.phone = '',\n    this.address = '',\n    this.city = '',\n"
        "    this.freightText = '',\n    required this.items,",
        "quote campos novos construtor")
_rep164("  String phone;\n  List<DebtItem> items;",
        "  String phone;\n  String address;\n  String city;\n"
        "  String freightText;\n  List<DebtItem> items;",
        "quote campos novos")
_rep164("        'phone': phone,\n        'items':",
        "        'phone': phone,\n        'address': address,\n"
        "        'city': city,\n        'freightText': freightText,\n"
        "        'items':",
        "quote toJson")
_rep164("        phone: (j['phone'] ?? '').toString(),",
        "        phone: (j['phone'] ?? '').toString(),\n"
        "        address: (j['address'] ?? '').toString(),\n"
        "        city: (j['city'] ?? '').toString(),\n"
        "        freightText: (j['freightText'] ?? '').toString(),",
        "quote fromJson")

# Texto do WhatsApp coerente, sem poluir: endereço/cidade e frete só
# quando preenchidos, fechamento do modelo.
_rep164("""    ..writeln('Validade: ${dates.format(quote.validUntil)}')
    ..writeln('');""",
        """    ..writeln('Validade: ${dates.format(quote.validUntil)}');
  final addressLine = [
    quote.address.trim(),
    quote.city.trim(),
  ].where((part) => part.isNotEmpty).join(' - ');
  if (addressLine.isNotEmpty) {
    buffer.writeln('Endereço: $addressLine');
  }
  buffer.writeln('');""",
        "texto endereço/cidade")
_rep164("""  if (quote.paymentText.trim().isNotEmpty) {
    buffer.writeln('Pagamento: ${quote.paymentText.trim()}');
  }
  if (store.pixKey.trim().isNotEmpty) {
    buffer.writeln('Pix para pagamento: ${store.pixKey.trim()}');
  }""",
        """  if (quote.paymentText.trim().isNotEmpty) {
    buffer.writeln('Pagamento: ${quote.paymentText.trim()}');
  }
  if (quote.freightText.trim().isNotEmpty) {
    buffer.writeln('Frete: ${quote.freightText.trim()}');
  }
  if (store.pixKey.trim().isNotEmpty) {
    buffer.writeln('Pix para pagamento: ${store.pixKey.trim()}');
  }""",
        "texto frete")
_rep164("  buffer.writeln('Qualquer dúvida, é só chamar. Obrigado!');",
        "  buffer.writeln('Agradecemos pela preferência!');",
        "texto fechamento")

# Formulário: campos opcionais endereço, cidade e frete
_rep164("  late final TextEditingController phone;",
        "  late final TextEditingController phone;\n"
        "  late final TextEditingController address;\n"
        "  late final TextEditingController city;\n"
        "  late final TextEditingController freight;",
        "form controllers")
_rep164("    phone = TextEditingController(text: q?.phone ?? '');",
        "    phone = TextEditingController(text: q?.phone ?? '');\n"
        "    address = TextEditingController(text: q?.address ?? '');\n"
        "    city = TextEditingController(text: q?.city ?? '');\n"
        "    freight = TextEditingController(text: q?.freightText ?? '');",
        "form init")
_rep164("    customerName.dispose();\n    phone.dispose();",
        "    customerName.dispose();\n    phone.dispose();\n"
        "    address.dispose();\n    city.dispose();\n    freight.dispose();",
        "form dispose")
_rep164("        phone: phone.text.trim(),\n        items: items,",
        "        phone: phone.text.trim(),\n"
        "        address: address.text.trim(),\n"
        "        city: city.text.trim(),\n"
        "        freightText: freight.text.trim(),\n"
        "        items: items,",
        "form salvar novo")
_rep164("        ..phone = phone.text.trim()\n        ..items = items",
        "        ..phone = phone.text.trim()\n"
        "        ..address = address.text.trim()\n"
        "        ..city = city.text.trim()\n"
        "        ..freightText = freight.text.trim()\n"
        "        ..items = items",
        "form salvar edição")
_rep164("""          const SizedBox(height: 16),
          const Text('Itens / serviços',""",
        """          const SizedBox(height: 10),
          TextField(
            controller: address,
            textCapitalization: TextCapitalization.words,
            decoration: const InputDecoration(
              labelText: 'Endereço do cliente (opcional)',
              hintText: 'Ex.: Rua das Flores, 123',
              border: OutlineInputBorder(),
            ),
          ),
          const SizedBox(height: 10),
          TextField(
            controller: city,
            textCapitalization: TextCapitalization.words,
            decoration: const InputDecoration(
              labelText: 'Cidade (opcional)',
              hintText: 'Ex.: Curitiba - PR',
              border: OutlineInputBorder(),
            ),
          ),
          const SizedBox(height: 16),
          const Text('Itens / serviços',""",
        "form endereço/cidade")
_rep164("""          const SizedBox(height: 10),
          TextField(
            controller: notes,""",
        """          const SizedBox(height: 10),
          TextField(
            controller: freight,
            decoration: const InputDecoration(
              labelText: 'Frete (opcional)',
              hintText: 'Ex.: grátis, ou R\\$ 30,00 por conta do cliente',
              helperText: 'Aparece nas condições do orçamento, sem somar no total',
              border: OutlineInputBorder(),
            ),
          ),
          const SizedBox(height: 10),
          TextField(
            controller: notes,""",
        "form frete")

# PDF novo, na estrutura do modelo
_pdf164 = r'''/// PDF profissional A4 do orçamento, na estrutura do modelo enviado
/// pelo Adriano: cabeçalho com logo e título ORÇAMENTO, dados do
/// cliente, itens em tabela numerada, total em destaque, condições e
/// observações. Nome da empresa uma vez só, no cabeçalho.
Future<Uint8List> _quotePdfBytes(AppStore store, Quote quote) async {
  final doc = pw.Document();
  final logo = _logoBytes(store);
  pw.ImageProvider? logoImage;
  if (logo != null) {
    try {
      logoImage = pw.MemoryImage(logo);
    } catch (_) {
      logoImage = null;
    }
  }
  final green = PdfColor.fromInt(0xFF0B7A3E);
  final dark = PdfColor.fromInt(0xFF17301F);
  final muted = PdfColor.fromInt(0xFF5F6F63);
  final light = PdfColor.fromInt(0xFFE5F5E9);
  final border = PdfColor.fromInt(0xFFC9D8CC);

  pw.Widget sectionTitle(String title) => pw.Container(
        width: double.infinity,
        padding: const pw.EdgeInsets.symmetric(horizontal: 8, vertical: 5),
        decoration: pw.BoxDecoration(color: light),
        child: pw.Text(title,
            style: pw.TextStyle(
                fontSize: 11,
                fontWeight: pw.FontWeight.bold,
                color: green)),
      );
  pw.Widget infoRow(String label, String value) => pw.Padding(
        padding: const pw.EdgeInsets.only(top: 4),
        child: pw.RichText(
          text: pw.TextSpan(children: [
            pw.TextSpan(
                text: '$label: ',
                style: pw.TextStyle(
                    fontSize: 10.5,
                    fontWeight: pw.FontWeight.bold,
                    color: dark)),
            pw.TextSpan(
                text: value,
                style: pw.TextStyle(fontSize: 10.5, color: dark)),
          ]),
        ),
      );
  pw.Widget cell(String text,
          {bool bold = false, bool right = false, bool center = false}) =>
      pw.Padding(
        padding: const pw.EdgeInsets.symmetric(horizontal: 6, vertical: 5),
        child: pw.Text(text,
            textAlign: center
                ? pw.TextAlign.center
                : (right ? pw.TextAlign.right : pw.TextAlign.left),
            style: pw.TextStyle(
                fontSize: 10,
                fontWeight: bold ? pw.FontWeight.bold : pw.FontWeight.normal,
                color: dark)),
      );
  pw.Widget headerCell(String text,
          {bool right = false, bool center = false}) =>
      pw.Padding(
        padding: const pw.EdgeInsets.symmetric(horizontal: 6, vertical: 6),
        child: pw.Text(text,
            textAlign: center
                ? pw.TextAlign.center
                : (right ? pw.TextAlign.right : pw.TextAlign.left),
            style: pw.TextStyle(
                color: PdfColors.white,
                fontWeight: pw.FontWeight.bold,
                fontSize: 9.5)),
      );

  var itemNumber = 0;
  pw.TableRow itemRow(String description, String quantity,
      double unitPrice, double total) {
    itemNumber += 1;
    return pw.TableRow(children: [
      cell('$itemNumber', center: true),
      cell(description),
      cell(quantity, center: true),
      cell(_pdfMoney(unitPrice), right: true),
      cell(_pdfMoney(total), right: true, bold: true),
    ]);
  }

  final validityDays =
      _dateOnly(quote.validUntil).difference(_dateOnly(quote.createdAt)).inDays;
  final conditions = <pw.Widget>[
    if (quote.paymentText.trim().isNotEmpty)
      infoRow('Forma de pagamento', quote.paymentText.trim()),
    if (store.pixKey.trim().isNotEmpty)
      infoRow('Pix para pagamento', store.pixKey.trim()),
    infoRow('Validade',
        '${dates.format(quote.validUntil)}${validityDays > 0 ? ' ($validityDays dias)' : ''}'),
    if (quote.deadlineText.trim().isNotEmpty)
      infoRow('Prazo de entrega', quote.deadlineText.trim()),
    if (quote.freightText.trim().isNotEmpty)
      infoRow('Frete', quote.freightText.trim()),
  ];

  doc.addPage(
    pw.MultiPage(
      pageFormat: PdfPageFormat.a4,
      margin: const pw.EdgeInsets.fromLTRB(42, 40, 42, 42),
      build: (context) => [
        // Cabeçalho: logo da empresa, nome uma vez e título ORÇAMENTO.
        pw.Row(crossAxisAlignment: pw.CrossAxisAlignment.center, children: [
          if (logoImage != null) ...[
            pw.Container(
              width: 78,
              height: 78,
              child: pw.Image(logoImage, fit: pw.BoxFit.contain),
            ),
            pw.SizedBox(width: 14),
          ],
          pw.Expanded(
            child: pw.Column(
                crossAxisAlignment: pw.CrossAxisAlignment.start,
                children: [
                  if (store.shopName.trim().isNotEmpty)
                    pw.Text(store.shopName.trim(),
                        style: pw.TextStyle(
                            fontSize: 17,
                            fontWeight: pw.FontWeight.bold,
                            color: dark)),
                  pw.Text('ORÇAMENTO',
                      style: pw.TextStyle(
                          fontSize: 24,
                          fontWeight: pw.FontWeight.bold,
                          color: green)),
                ]),
          ),
          pw.Column(
              crossAxisAlignment: pw.CrossAxisAlignment.end,
              children: [
                pw.Text('Nº ${quote.number}',
                    style: pw.TextStyle(
                        fontSize: 12,
                        fontWeight: pw.FontWeight.bold,
                        color: dark)),
                pw.SizedBox(height: 3),
                pw.Text('Data: ${dates.format(quote.createdAt)}',
                    style: pw.TextStyle(fontSize: 10.5, color: muted)),
              ]),
        ]),
        pw.SizedBox(height: 12),
        pw.Container(height: 2, color: green),
        pw.SizedBox(height: 14),
        sectionTitle('DADOS DO CLIENTE'),
        infoRow('Cliente', quote.customerName),
        if (quote.phone.trim().isNotEmpty)
          infoRow('Telefone', quote.phone.trim()),
        if (quote.address.trim().isNotEmpty)
          infoRow('Endereço', quote.address.trim()),
        if (quote.city.trim().isNotEmpty)
          infoRow('Cidade', quote.city.trim()),
        pw.SizedBox(height: 16),
        sectionTitle('ITENS DO ORÇAMENTO'),
        pw.SizedBox(height: 8),
        pw.Table(
          border: pw.TableBorder.all(color: border),
          columnWidths: const {
            0: pw.FlexColumnWidth(0.7),
            1: pw.FlexColumnWidth(4),
            2: pw.FlexColumnWidth(0.9),
            3: pw.FlexColumnWidth(1.6),
            4: pw.FlexColumnWidth(1.6),
          },
          children: [
            pw.TableRow(
              decoration: pw.BoxDecoration(color: green),
              children: [
                headerCell('Item', center: true),
                headerCell('Descrição do produto/serviço'),
                headerCell('Qtd.', center: true),
                headerCell('Valor unit.', right: true),
                headerCell('Total', right: true),
              ],
            ),
            for (final item in quote.items)
              itemRow(
                  item.description.trim().isEmpty
                      ? 'Item'
                      : item.description.trim(),
                  _fmtQuantity(item.quantity),
                  item.unitPrice,
                  item.subtotal),
            if (quote.laborCost > 0)
              itemRow('Mão de obra', '1', quote.laborCost, quote.laborCost),
            if (quote.materialCost > 0)
              itemRow('Material', '1', quote.materialCost, quote.materialCost),
          ],
        ),
        pw.SizedBox(height: 12),
        pw.Align(
          alignment: pw.Alignment.centerRight,
          child: pw.Container(
            width: 260,
            child: pw.Column(children: [
              pw.Row(
                  mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
                  children: [
                    pw.Text('Subtotal',
                        style: pw.TextStyle(fontSize: 11, color: dark)),
                    pw.Text(_pdfMoney(quote.subtotal),
                        style: pw.TextStyle(fontSize: 11, color: dark)),
                  ]),
              if (quote.discount > 0) ...[
                pw.SizedBox(height: 4),
                pw.Row(
                    mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
                    children: [
                      pw.Text('Desconto',
                          style: pw.TextStyle(fontSize: 11, color: dark)),
                      pw.Text('-${_pdfMoney(quote.discount)}',
                          style: pw.TextStyle(fontSize: 11, color: dark)),
                    ]),
              ],
              pw.SizedBox(height: 8),
              pw.Container(
                padding:
                    const pw.EdgeInsets.symmetric(horizontal: 12, vertical: 9),
                decoration: pw.BoxDecoration(
                    color: green,
                    borderRadius: pw.BorderRadius.circular(8)),
                child: pw.Row(
                    mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
                    children: [
                      pw.Text('VALOR TOTAL',
                          style: pw.TextStyle(
                              fontSize: 12,
                              fontWeight: pw.FontWeight.bold,
                              color: PdfColors.white)),
                      pw.Text(_pdfMoney(quote.total),
                          style: pw.TextStyle(
                              fontSize: 16,
                              fontWeight: pw.FontWeight.bold,
                              color: PdfColors.white)),
                    ]),
              ),
            ]),
          ),
        ),
        pw.SizedBox(height: 18),
        sectionTitle('CONDIÇÕES DO ORÇAMENTO'),
        ...conditions,
        if (quote.notes.trim().isNotEmpty) ...[
          pw.SizedBox(height: 16),
          sectionTitle('OBSERVAÇÕES'),
          pw.Padding(
            padding: const pw.EdgeInsets.only(top: 5),
            child: pw.Text(quote.notes.trim(),
                style: pw.TextStyle(fontSize: 10.5, color: dark)),
          ),
        ],
        pw.SizedBox(height: 30),
        pw.Center(
          child: pw.Text('Agradecemos pela preferência!',
              style: pw.TextStyle(
                  fontSize: 12,
                  fontWeight: pw.FontWeight.bold,
                  color: green)),
        ),
      ],
    ),
  );
  return doc.save();
}

'''
_pdf_start164 = s.find("/// PDF profissional A4 do orçamento, com a logo da empresa quando houver.")
_pdf_end164 = s.find("Future<void> _shareQuotePdf(", _pdf_start164)
if _pdf_start164 < 0 or _pdf_end164 < 0:
    print("::error::Função do PDF não localizada (1.16.4).", flush=True)
    raise SystemExit("Função do PDF não localizada (1.16.4).")
s = s[:_pdf_start164] + _pdf164 + s[_pdf_end164:]

for _needle164 in ("DADOS DO CLIENTE", "ITENS DO ORÇAMENTO",
                   "Descrição do produto/serviço", "Valor unit.",
                   "VALOR TOTAL", "CONDIÇÕES DO ORÇAMENTO",
                   "OBSERVAÇÕES", "Agradecemos pela preferência!",
                   "Endereço do cliente (opcional)", "Frete (opcional)",
                   "Logo da empresa", "Escolher foto/logo"):
    if _needle164 not in s:
        print(f"::error::Correção não localizada (1.16.4): {_needle164}",
              flush=True)
        raise SystemExit(f"Correção não localizada (1.16.4): {_needle164}")
if "Cleanup" in s:
    print("::error::Nome do modelo vazou para o app (1.16.4).", flush=True)
    raise SystemExit("Nome do modelo vazou para o app (1.16.4).")

if "'1.16.3'" not in s:
    print("::error::Rótulo de versão não localizado (1.16.4).", flush=True)
    raise SystemExit("Rótulo de versão não localizado (1.16.4).")
s = s.replace("'1.16.3'", "'1.16.4'")
_pubspec_1164 = Path("pubspec.yaml")
_p1164 = _pubspec_1164.read_text()
if "version: 1.16.3+42" not in _p1164:
    print("::error::Versão do pubspec não localizada (1.16.4).", flush=True)
    raise SystemExit("Versão do pubspec não localizada (1.16.4).")
_pubspec_1164.write_text(
    _p1164.replace("version: 1.16.3+42", "version: 1.16.4+43", 1))
main.write_text(s)
print("Versão 1.16.4: PDF do orçamento no modelo enviado (dados do "
      "cliente com endereço/cidade, itens numerados, valor total em "
      "destaque, condições com frete, observações), sem copiar a marca "
      "do modelo.")

# --- 1.16.5: abas alinhadas + enviar lista de produtos no WhatsApp ---
# Pedidos do Adriano com print da barra inferior: "Orçamentos" quebrava
# em duas linhas e desalinhava as 7 abas; e a lista de produtos precisa
# poder ser enviada ao cliente no WhatsApp quando ele pedir.
_s165 = main.read_text()

def _rep165(old, new, label):
    global _s165
    if old not in _s165:
        print(f"::error::Trecho não localizado (1.16.5): {label}",
              flush=True)
        raise SystemExit(f"Trecho não localizado (1.16.5): {label}")
    _s165 = _s165.replace(old, new, 1)

# 1) Rótulos das 7 abas em uma linha só, mesma altura: fonte 9
# (era 10,5 e "Orçamentos" quebrava) com redução automática só do
# nome que não couber na largura da aba, para nunca quebrar nem
# desalinhar; aba ativa continua em destaque.
_nav_helper165 = r'''
/// Aba da barra inferior com ícone e nome em uma linha só: a fonte
/// é menor (9) e o nome reduz sozinho se a tela for estreita, em
/// vez de quebrar em duas linhas e desalinhar as 7 abas.
Widget _navTabIcon(IconData icon, String label, bool selected) {
  final color = selected ? _brandDark : _muted;
  return Column(mainAxisSize: MainAxisSize.min, children: [
    Icon(icon, size: 23, color: color),
    const SizedBox(height: 2),
    SizedBox(
      width: 52,
      height: 11,
      child: FittedBox(
        fit: BoxFit.scaleDown,
        child: Text(label,
            maxLines: 1,
            softWrap: false,
            style: TextStyle(
                fontSize: 9,
                height: 1,
                letterSpacing: -0.2,
                fontWeight:
                    selected ? FontWeight.w800 : FontWeight.w600,
                color: color)),
      ),
    ),
  ]);
}

NavigationDestination _navTab(
        IconData icon, IconData selectedIcon, String label, bool selected) =>
    NavigationDestination(
      icon: _navTabIcon(icon, label, selected),
      selectedIcon: _navTabIcon(selectedIcon, label, true),
      label: '',
      tooltip: label,
    );

class HomePage extends StatefulWidget {
'''
_rep165("class HomePage extends StatefulWidget {\n", _nav_helper165,
        "aba com nome em uma linha")
_rep165(
    """        bottomNavigationBar: NavigationBar(labelTextStyle: WidgetStateProperty.all(const TextStyle(fontSize: 10.5, fontWeight: FontWeight.w600)), selectedIndex: index, onDestinationSelected: (v) => setState(() {
              index = v;
              if (v == 2) customersFilter = 'todos';
            }),
          destinations: const [
            NavigationDestination(icon: Icon(Icons.home_outlined), selectedIcon: Icon(Icons.home), label: 'Início'),
            NavigationDestination(icon: Icon(Icons.point_of_sale_outlined), selectedIcon: Icon(Icons.point_of_sale), label: 'Vendas'),
            NavigationDestination(icon: Icon(Icons.people_outline), selectedIcon: Icon(Icons.people), label: 'Clientes'),
            NavigationDestination(icon: Icon(Icons.inventory_2_outlined), selectedIcon: Icon(Icons.inventory_2), label: 'Produtos'),
            NavigationDestination(icon: Icon(Icons.request_quote_outlined), selectedIcon: Icon(Icons.request_quote), label: 'Orçamentos'),
            NavigationDestination(icon: Icon(Icons.sell_outlined), selectedIcon: Icon(Icons.sell), label: 'Preço'),
            NavigationDestination(icon: Icon(Icons.calculate_outlined), selectedIcon: Icon(Icons.calculate), label: 'Gestão'),
          ]),""",
    """        bottomNavigationBar: NavigationBar(
          labelBehavior: NavigationDestinationLabelBehavior.alwaysHide,
          selectedIndex: index,
          onDestinationSelected: (v) => setState(() {
            index = v;
            if (v == 2) customersFilter = 'todos';
          }),
          destinations: [
            _navTab(Icons.home_outlined, Icons.home, 'Início', index == 0),
            _navTab(Icons.point_of_sale_outlined, Icons.point_of_sale,
                'Vendas', index == 1),
            _navTab(Icons.people_outline, Icons.people, 'Clientes',
                index == 2),
            _navTab(Icons.inventory_2_outlined, Icons.inventory_2,
                'Produtos', index == 3),
            _navTab(Icons.request_quote_outlined, Icons.request_quote,
                'Orçamentos', index == 4),
            _navTab(Icons.sell_outlined, Icons.sell, 'Preço', index == 5),
            _navTab(Icons.calculate_outlined, Icons.calculate, 'Gestão',
                index == 6),
          ],
        ),""",
    "barra inferior alinhada")

# 2) Texto da lista de produtos: nome da empresa uma vez só, um
# produto por linha com preço, Pix só quando já cadastrado. Com
# busca ativa, a mensagem diz que é só o resultado da busca.
_product_list165 = r'''
/// Texto da lista de produtos para enviar ao cliente no WhatsApp:
/// nome da empresa uma vez só, um produto por linha com o preço e
/// Pix apenas quando já houver chave cadastrada.
String _productListText(AppStore store, List<Product> visible,
    {required String query}) {
  final buffer = StringBuffer();
  if (store.shopName.trim().isNotEmpty) {
    buffer.writeln('*${store.shopName.trim()}*');
  }
  buffer.writeln('*Lista de produtos*');
  if (query.trim().isNotEmpty) {
    buffer.writeln('(produtos da busca: ${query.trim()})');
  }
  buffer.writeln('');
  for (final product in visible) {
    buffer.writeln('• ${product.name} — ${money.format(product.price)}');
  }
  if (store.pixKey.trim().isNotEmpty) {
    buffer
      ..writeln('')
      ..writeln('Pix para pagamento: ${store.pixKey.trim()}');
  }
  buffer.writeln('Qualquer dúvida, é só chamar. Obrigado!');
  return buffer.toString().trim();
}

/// Aba Produtos: lista cadastrada com nome e preço, busca, novo
'''
_rep165(
    "/// Aba Produtos: lista cadastrada com nome e preço, busca, novo\n",
    _product_list165,
    "texto da lista de produtos")

# Botões visíveis logo abaixo da busca: enviar a lista (só os
# produtos visíveis/filtrados) ou copiar. Lista vazia avisa em vez
# de compartilhar texto vazio.
_product_buttons165 = r'''      Padding(
        padding: const EdgeInsets.fromLTRB(12, 4, 12, 4),
        child: Row(children: [
          Expanded(
            child: FilledButton.icon(
              onPressed: () async {
                if (visible.isEmpty) {
                  ScaffoldMessenger.of(context).showSnackBar(SnackBar(
                      content: Text(store.products.isEmpty
                          ? 'Nenhum produto cadastrado para enviar. '
                              'Toque em Novo produto e cadastre o '
                              'primeiro, com nome e preço.'
                          : 'Nenhum produto nessa busca para enviar. '
                              'Limpe a busca para enviar a lista '
                              'inteira.')));
                  return;
                }
                final text = _productListText(store, visible,
                    query: _search.text);
                try {
                  await SharePlus.instance.share(ShareParams(
                      text: text, subject: 'Lista de produtos'));
                } catch (_) {
                  await Clipboard.setData(ClipboardData(text: text));
                  if (context.mounted) {
                    ScaffoldMessenger.of(context).showSnackBar(
                        const SnackBar(
                            content: Text(
                                'Não deu para abrir o compartilhamento. '
                                'A lista foi copiada: cole no WhatsApp '
                                'do cliente.')));
                  }
                }
              },
              icon: const Icon(Icons.chat),
              label: const Text('Enviar lista no WhatsApp',
                  maxLines: 1, softWrap: false),
            ),
          ),
          const SizedBox(width: 8),
          OutlinedButton.icon(
            onPressed: () async {
              if (visible.isEmpty) {
                ScaffoldMessenger.of(context).showSnackBar(SnackBar(
                    content: Text(store.products.isEmpty
                        ? 'Nenhum produto cadastrado para copiar. '
                            'Toque em Novo produto e cadastre o '
                            'primeiro, com nome e preço.'
                        : 'Nenhum produto nessa busca para copiar. '
                            'Limpe a busca para copiar a lista '
                            'inteira.')));
                return;
              }
              await Clipboard.setData(ClipboardData(
                  text: _productListText(store, visible,
                      query: _search.text)));
              if (context.mounted) {
                ScaffoldMessenger.of(context).showSnackBar(
                    const SnackBar(
                        content: Text('Lista de produtos copiada.')));
              }
            },
            icon: const Icon(Icons.copy),
            label: const Text('Copiar lista',
                maxLines: 1, softWrap: false),
          ),
        ]),
      ),
      if (query.isNotEmpty)
        Padding(
          padding: const EdgeInsets.fromLTRB(16, 0, 16, 4),
          child: Align(
            alignment: Alignment.centerLeft,
            child: Text(
              visible.isEmpty
                  ? 'Busca ativa: nenhum produto para enviar.'
                  : 'Busca ativa: vai enviar só '
                      '${visible.length == 1 ? 'o produto' : 'os ${visible.length} produtos'} '
                      'desta busca. Limpe a busca para enviar a '
                      'lista inteira.',
              style: const TextStyle(fontSize: 12.5, color: _muted),
            ),
          ),
        ),
      Padding(
        padding: const EdgeInsets.fromLTRB(16, 4, 16, 4),
        child: Align(
          alignment: Alignment.centerLeft,
          child: Text(
            store.products.isEmpty
'''
_rep165(
    """      Padding(
        padding: const EdgeInsets.fromLTRB(16, 4, 16, 4),
        child: Align(
          alignment: Alignment.centerLeft,
          child: Text(
            store.products.isEmpty
""",
    _product_buttons165,
    "botões enviar/copiar lista de produtos")

for _needle165 in ("Enviar lista no WhatsApp", "Copiar lista",
                   "Lista de produtos", "fontSize: 9,",
                   "'Orçamentos', index == 4", "BoxFit.scaleDown"):
    if _needle165 not in _s165:
        print(f"::error::Correção não localizada (1.16.5): {_needle165}",
              flush=True)
        raise SystemExit(f"Correção não localizada (1.16.5): {_needle165}")
if "fontSize: 10.5, fontWeight: FontWeight.w600" in _s165:
    print("::error::Fonte antiga das abas ainda presente (1.16.5).",
          flush=True)
    raise SystemExit("Fonte antiga das abas ainda presente (1.16.5).")

if "'1.16.4'" not in _s165:
    print("::error::Rótulo de versão não localizado (1.16.5).",
          flush=True)
    raise SystemExit("Rótulo de versão não localizado (1.16.5).")
_s165 = _s165.replace("'1.16.4'", "'1.16.5'")
_pubspec_1165 = Path("pubspec.yaml")
_p1165 = _pubspec_1165.read_text()
if "version: 1.16.4+43" not in _p1165:
    print("::error::Versão do pubspec não localizada (1.16.5).",
          flush=True)
    raise SystemExit("Versão do pubspec não localizada (1.16.5).")
_pubspec_1165.write_text(
    _p1165.replace("version: 1.16.4+43", "version: 1.16.5+44", 1))
main.write_text(_s165)
print("Versão 1.16.5: fonte menor e alinhada nas 7 abas "
      "(Orçamentos em uma linha só) e botões Enviar lista no "
      "WhatsApp / Copiar lista na aba Produtos, enviando só os "
      "produtos visíveis quando há busca.")

# --- 1.16.6: lista de produtos sem Pix e envio para contato no WhatsApp ---
# Pedido do Adriano com print: na lista de produtos tirar o Pix porque
# é só lista, deixar o nome da empresa, e ter opção real de enviar no
# WhatsApp escolhendo o contato (antes só copiava para transferência).
_s166 = main.read_text()

def _rep166(old, new, label):
    global _s166
    if old not in _s166:
        print(f"::error::Trecho não localizado (1.16.6): {label}",
              flush=True)
        raise SystemExit(f"Trecho não localizado (1.16.6): {label}")
    _s166 = _s166.replace(old, new, 1)

# 1) Lista é só lista: sem linha de Pix. O Pix continua em orçamento,
# cobrança, relatório e recibos, que usam outras mensagens.
_rep166(
    "/// nome da empresa uma vez só, um produto por linha com o preço e\n"
    "/// Pix apenas quando já houver chave cadastrada.",
    "/// nome da empresa uma vez só e um produto por linha com o preço.\n"
    "/// Sem Pix: é só a lista para o cliente escolher.",
    "comentário da lista sem Pix")
_rep166(
    """  if (store.pixKey.trim().isNotEmpty) {
    buffer
      ..writeln('')
      ..writeln('Pix para pagamento: ${store.pixKey.trim()}');
  }
  buffer.writeln('Qualquer dúvida, é só chamar. Obrigado!');""",
    """  buffer
    ..writeln('')
    ..writeln('Qualquer dúvida, é só chamar. Obrigado!');""",
    "tirar Pix da lista de produtos")

# 2) Escolha do contato: cliente cadastrado com WhatsApp válido ou
# número digitado, abrindo o WhatsApp já com a lista pronta. Copiar e
# compartilhar continuam como opções secundárias, rotuladas.
_product_whatsapp166 = r'''
/// Escolha do contato para enviar a lista de produtos: cliente
/// cadastrado com WhatsApp válido ou número digitado com DDD.
/// Abre o WhatsApp do contato já com a lista pronta; copiar e
/// compartilhar ficam como opções secundárias.
Future<void> _showProductListWhatsAppDialog(
    BuildContext context, AppStore store, String text) async {
  final customers = store.customers
      .where((c) => _normalizePhone(c.phone) != null)
      .toList()
    ..sort((a, b) =>
        a.name.toLowerCase().compareTo(b.name.toLowerCase()));
  final search = TextEditingController();
  final phone = TextEditingController();
  String? selectedCustomerId;
  String? error;
  await showDialog<void>(
    context: context,
    builder: (dialogContext) => StatefulBuilder(
      builder: (dialogContext, setState) {
        final query = search.text.trim().toLowerCase();
        final queryDigits = query.replaceAll(RegExp(r'[^0-9]'), '');
        final filtered = customers
            .where((c) =>
                query.isEmpty ||
                c.name.toLowerCase().contains(query) ||
                (queryDigits.isNotEmpty &&
                    c.phone
                        .replaceAll(RegExp(r'[^0-9]'), '')
                        .contains(queryDigits)))
            .toList();
        return AlertDialog(
          title: const Text('Enviar lista no WhatsApp'),
          content: SizedBox(
            width: double.maxFinite,
            child: SingleChildScrollView(
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  const Text(
                      'Escolha um cliente cadastrado ou digite o '
                      'número. O WhatsApp abre já com a lista pronta '
                      'para enviar.'),
                  if (customers.isNotEmpty) ...[
                    const SizedBox(height: 12),
                    TextField(
                      controller: search,
                      onChanged: (_) => setState(() {}),
                      decoration: InputDecoration(
                        labelText: 'Buscar cliente cadastrado',
                        prefixIcon: const Icon(Icons.search),
                        filled: true,
                        fillColor: Colors.white,
                        border: OutlineInputBorder(
                            borderRadius: BorderRadius.circular(12)),
                      ),
                    ),
                    const SizedBox(height: 8),
                    ConstrainedBox(
                      constraints: const BoxConstraints(maxHeight: 220),
                      child: filtered.isEmpty
                          ? const Padding(
                              padding: EdgeInsets.symmetric(vertical: 12),
                              child: Text(
                                  'Nenhum cliente nessa busca. Limpe a '
                                  'busca ou digite o número abaixo.'),
                            )
                          : ListView.builder(
                              shrinkWrap: true,
                              itemCount: filtered.length,
                              itemBuilder: (context, i) {
                                final customer = filtered[i];
                                final selected =
                                    customer.id == selectedCustomerId;
                                return ListTile(
                                  dense: true,
                                  leading: const Icon(
                                      Icons.person_outline),
                                  title: Text(customer.name),
                                  subtitle: Text(customer.phone),
                                  trailing: selected
                                      ? const Icon(Icons.check_circle,
                                          color: _brandDark)
                                      : null,
                                  selected: selected,
                                  onTap: () => setState(() {
                                    selectedCustomerId = customer.id;
                                    phone.text = customer.phone;
                                    error = null;
                                  }),
                                );
                              },
                            ),
                    ),
                  ] else
                    const Padding(
                      padding: EdgeInsets.only(top: 12),
                      child: Text(
                          'Nenhum cliente com WhatsApp válido '
                          'cadastrado. Digite o número abaixo.'),
                    ),
                  const SizedBox(height: 12),
                  TextField(
                    controller: phone,
                    keyboardType: TextInputType.phone,
                    onChanged: (_) => setState(() {
                      selectedCustomerId = null;
                      error = null;
                    }),
                    decoration: InputDecoration(
                      labelText: 'Número do WhatsApp',
                      hintText: '(41) 99999-9999',
                      helperText:
                          'Com DDD. Ex.: (41) 99999-9999',
                      errorText: error,
                      prefixIcon: const Icon(Icons.chat_outlined),
                      filled: true,
                      fillColor: Colors.white,
                      border: OutlineInputBorder(
                          borderRadius: BorderRadius.circular(12)),
                    ),
                  ),
                  const SizedBox(height: 12),
                  FilledButton.icon(
                    onPressed: () async {
                      final target = phone.text.trim();
                      if (_normalizePhone(target) == null) {
                        setState(() {
                          error = 'Número inválido. Confira o DDD '
                              'e o número, ex.: (41) 99999-9999.';
                        });
                        return;
                      }
                      Navigator.pop(dialogContext);
                      await _openWhatsApp(context, target, text);
                    },
                    icon: const Icon(Icons.chat),
                    label: const Text(
                        'Abrir WhatsApp e enviar lista'),
                  ),
                  const SizedBox(height: 8),
                  Row(children: [
                    Expanded(
                      child: OutlinedButton.icon(
                        onPressed: () async {
                          await Clipboard.setData(
                              ClipboardData(text: text));
                          if (dialogContext.mounted) {
                            Navigator.pop(dialogContext);
                          }
                          if (context.mounted) {
                            ScaffoldMessenger.of(context)
                                .showSnackBar(const SnackBar(
                                    content: Text(
                                        'Lista de produtos copiada.')));
                          }
                        },
                        icon: const Icon(Icons.copy),
                        label: const Text('Copiar lista'),
                      ),
                    ),
                    const SizedBox(width: 8),
                    Expanded(
                      child: OutlinedButton.icon(
                        onPressed: () async {
                          Navigator.pop(dialogContext);
                          try {
                            await SharePlus.instance.share(ShareParams(
                                text: text,
                                subject: 'Lista de produtos'));
                          } catch (_) {
                            await Clipboard.setData(
                                ClipboardData(text: text));
                            if (context.mounted) {
                              ScaffoldMessenger.of(context)
                                  .showSnackBar(const SnackBar(
                                      content: Text(
                                          'Não deu para abrir o '
                                          'compartilhamento. A lista '
                                          'foi copiada: cole no '
                                          'WhatsApp do cliente.')));
                            }
                          }
                        },
                        icon: const Icon(Icons.share),
                        label: const Text('Compartilhar lista'),
                      ),
                    ),
                  ]),
                ],
              ),
            ),
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(dialogContext),
              child: const Text('Cancelar'),
            ),
          ],
        );
      },
    ),
  );
  search.dispose();
  phone.dispose();
}

/// Aba Produtos: lista cadastrada com nome e preço, busca, novo
'''
_rep166(
    "/// Aba Produtos: lista cadastrada com nome e preço, busca, novo\n",
    _product_whatsapp166,
    "escolha de contato da lista")

# Número digitado com prefixo internacional 00 também é aceito
# (espaços, parênteses e traço já eram ignorados na normalização).
_rep166(
    """  var digits = raw.replaceAll(RegExp(r'[^0-9]'), '');
  if (digits.startsWith('0')) digits = digits.substring(1);""",
    """  var digits = raw.replaceAll(RegExp(r'[^0-9]'), '');
  if (digits.startsWith('00')) digits = digits.substring(2);
  if (digits.startsWith('0')) digits = digits.substring(1);""",
    "prefixo internacional no telefone")

# Botão principal abre a escolha do contato, em vez de só abrir o
# compartilhamento genérico (que no aparelho dele só copiou).
_rep166(
    """                final text = _productListText(store, visible,
                    query: _search.text);
                try {
                  await SharePlus.instance.share(ShareParams(
                      text: text, subject: 'Lista de produtos'));
                } catch (_) {
                  await Clipboard.setData(ClipboardData(text: text));
                  if (context.mounted) {
                    ScaffoldMessenger.of(context).showSnackBar(
                        const SnackBar(
                            content: Text(
                                'Não deu para abrir o compartilhamento. '
                                'A lista foi copiada: cole no WhatsApp '
                                'do cliente.')));
                  }
                }""",
    """                final text = _productListText(store, visible,
                    query: _search.text);
                await _showProductListWhatsAppDialog(
                    context, store, text);""",
    "botão principal abre escolha do contato")

for _needle166 in ("Enviar lista no WhatsApp",
                   "Abrir WhatsApp e enviar lista",
                   "Buscar cliente cadastrado",
                   "Número do WhatsApp",
                   "Compartilhar lista",
                   "Copiar lista",
                   "_showProductListWhatsAppDialog"):
    if _needle166 not in _s166:
        print(f"::error::Correção não localizada (1.16.6): {_needle166}",
              flush=True)
        raise SystemExit(f"Correção não localizada (1.16.6): {_needle166}")

# A função da lista não pode voltar a citar Pix/chave; as outras
# mensagens (orçamento, cobrança, recibos) mantêm o Pix.
_start166 = _s166.index("String _productListText")
_end166 = _s166.index("/// Escolha do contato para enviar a lista")
_list_fn166 = _s166[_start166:_end166]
if "pixKey" in _list_fn166 or "Pix" in _list_fn166:
    print("::error::Pix ainda presente na lista de produtos (1.16.6).",
          flush=True)
    raise SystemExit("Pix ainda presente na lista de produtos (1.16.6).")
if _s166.count("Pix para pagamento") < 3:
    print("::error::Pix sumiu das outras mensagens (1.16.6).",
          flush=True)
    raise SystemExit("Pix sumiu das outras mensagens (1.16.6).")

if "'1.16.5'" not in _s166:
    print("::error::Rótulo de versão não localizado (1.16.6).",
          flush=True)
    raise SystemExit("Rótulo de versão não localizado (1.16.6).")
_s166 = _s166.replace("'1.16.5'", "'1.16.6'")
_pubspec_1166 = Path("pubspec.yaml")
_p1166 = _pubspec_1166.read_text()
if "version: 1.16.5+44" not in _p1166:
    print("::error::Versão do pubspec não localizada (1.16.6).",
          flush=True)
    raise SystemExit("Versão do pubspec não localizada (1.16.6).")
_pubspec_1166.write_text(
    _p1166.replace("version: 1.16.5+44", "version: 1.16.6+45", 1))
main.write_text(_s166)
print("Versão 1.16.6: lista de produtos sem Pix (só nome da empresa, "
      "produtos e preços) e envio no WhatsApp escolhendo cliente "
      "cadastrado ou digitando o número, com copiar/compartilhar "
      "como opções secundárias.")
