from pathlib import Path
import re

main = Path("lib/main.dart")
s = main.read_text()
# Temporary source inspection for the debt-entry dialog.
if "Future<void> _addDebt" in s:
    start = s.index("Future<void> _addDebt")
    print("DEBT_DIALOG_SOURCE_START\\n" + s[start:start+9000] + "\\nDEBT_DIALOG_SOURCE_END")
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
        "  void pay(Debt debt, double amount) {\n    debt.paid = (debt.paid + amount).clamp(0, debt.amount).toDouble();\n    save();\n  }\n\n  void deleteCustomer(String customerId) {\n    customers.removeWhere((c) => c.id == customerId);\n    debts.removeWhere((d) => d.customerId == customerId);\n    save();\n  }"
    )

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
          ],
        )),
      ));
    }).toList());
}

Future<void> _confirmDeleteCustomer(BuildContext context, AppStore store, Customer customer, double balance) async {
  final linkedDebts = store.debts.where((d) => d.customerId == customer.id).length;
  final ok = await showDialog<bool>(context: context, builder: (dialogContext) => AlertDialog(
    title: const Text('Excluir cliente?'),
    content: Text('Deseja excluir ${customer.name}? Esta ação também apagará ${linkedDebts} fiado(s) vinculado(s), incluindo o saldo de ${money.format(balance)}. Não será possível desfazer.'),
    actions: [
      TextButton(onPressed: () => Navigator.pop(dialogContext, false), child: const Text('Cancelar')),
      FilledButton.tonal(
        style: FilledButton.styleFrom(foregroundColor: Colors.red),
        onPressed: () => Navigator.pop(dialogContext, true),
        child: const Text('Excluir tudo'),
      ),
    ],
  ));
  if (ok == true) {
    store.deleteCustomer(customer.id);
    if (context.mounted) ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Cliente e fiados vinculados excluídos.')));
  }
}
'''
s, count = re.subn(r'class CustomersPage extends StatelessWidget \{.*?(?=\nclass DebtsPage extends StatelessWidget \{)', customers_page, s, count=1, flags=re.S)
if count != 1:
    raise SystemExit("Não foi possível atualizar a tela de clientes.")

add_customer = r'''
Future<void> _addCustomer(BuildContext context, AppStore store) async {
  final name = TextEditingController();
  final phone = TextEditingController();

  Future<void> chooseContact(BuildContext dialogContext, StateSetter setDialogState) async {
    try {
      // Abre o seletor nativo do Android/iOS, em vez de tentar listar os contatos
      // dentro do aplicativo. O próprio sistema apresenta a agenda ao usuário.
      final Contact? selected = await FlutterContacts.openExternalPick();
      if (!dialogContext.mounted || selected == null) return;

      // Alguns aparelhos retornam apenas o registro básico; recarrega os campos
      // para garantir nome e telefones antes de preencher o cadastro.
      final Contact? fullContact = await FlutterContacts.getContact(selected.id);
      final contact = fullContact ?? selected;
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
      final response = await http.get(Uri.parse('https://raw.githubusercontent.com/ssousaadriano-tech/fiado-facil/main/update.json')).timeout(const Duration(seconds: 12));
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
      if (mounted && latest.isNotEmpty && url.startsWith('https://') && compare(latest, info.version) > 0) {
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
p=re.sub(r"(?m)^version:.*$","version: 1.0.1+2",p,count=1)
pubspec.write_text(p)
main.write_text(s)
