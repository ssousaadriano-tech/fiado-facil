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
p=re.sub(r"(?m)^version:.*$","version: 1.0.5+6",p,count=1)
pubspec.write_text(p)
# Keep the About dialog version in sync with pubspec/update.json.
s=s.replace("applicationVersion: '0.1.0'","applicationVersion: '1.0.5'")
main.write_text(s)
