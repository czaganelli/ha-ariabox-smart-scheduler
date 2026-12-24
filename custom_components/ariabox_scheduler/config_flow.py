import voluptuous as vol
from homeassistant import config_entries, data_entry_flow
from homeassistant.helpers import entity_registry as er
from homeassistant.util import slugify
import asyncio
from homeassistant.helpers import selector as s
from . import DOMAIN

def number(lo,hi,step=1):
    return s.NumberSelector(s.NumberSelectorConfig(min=lo,max=hi,step=step,mode=s.NumberSelectorMode.BOX))
def entity(domain,multiple=False):
    return s.EntitySelector(s.EntitySelectorConfig(domain=domain,multiple=multiple))
def schema(fields,data):
    result={}
    for key,default,selector in fields:
        value=data.get(key,default)
        if key in ('winter_month','winter_day','summer_month','summer_day'):
            marker=data_entry_flow.Required(key,default=value,visible={'field':'indoor_auto','value':False})
        else:
            marker=vol.Required(key,default=value)
        result[marker]=selector
    return vol.Schema(result)


def ordered(settings):
    return float(settings.get('winter',20)) < float(settings.get('summer',26))



GENERAL=[('enabled',False,bool),('monitor_only',True,bool),('indoor_auto',False,bool),('winter',20,number(10,30,.5)),('summer',26,number(10,30,.5)),('winter_month',10,number(1,12)),('winter_day',15,number(1,31)),('summer_month',4,number(1,12)),('summer_day',15,number(1,31)),('delta',.5,number(0,5,.5)),('lock',True,bool),('lock_delay',30,number(0,600)),('adaptive',True,bool),('learning_days',10,number(7,90)),('max_advance',360,number(30,720)),('fallback_advance',120,number(0,720)),('advance_margin',20,number(0,30)),('min_on',900,number(0,3600)),('min_off',600,number(0,3600)),('fv',False,bool),('export_positive',True,bool),('power_kw',False,bool),('reserve',5,number(0,500)),('surplus_step',10,number(1,500)),('max_offset',2,number(0,5,.5))]
class Flow(config_entries.ConfigFlow,domain=DOMAIN):
    VERSION=1
    MINOR_VERSION=2
    async def async_step_user(self,user_input=None):
        if self._async_current_entries(): return self.async_abort(reason='single_instance_allowed')
        if user_input is not None:return self.async_create_entry(title='Ariabox Smart Scheduler',data={})
        return self.async_show_form(step_id='user',data_schema=vol.Schema({}))
    @staticmethod
    def async_get_options_flow(config_entry):return Options()
class Options(config_entries.OptionsFlow):
    async def async_step_init(self,user_input=None):
        return self.async_show_menu(step_id='init',menu_options=['general','sources','group','edit_group','delete_group','create_calendar','help'])
    async def async_step_help(self,user_input=None):
        """Show documentation without modifying scheduler configuration."""
        if user_input is not None:
            return await self.async_step_init()
        return self.async_show_form(step_id='help',data_schema=vol.Schema({}))
    def save(self,**changes):
        return self.async_create_entry(title='',data={**self.config_entry.options,**changes})

    async def create_local_calendar(self,name):
        """Create a real Local Calendar config entry; return its registered entity ID.

        Do not guess entity ids: they can be overridden in Home Assistant.
        The name is not recorded as an option until a calendar entity exists.
        """
        name=name.strip()
        if not name:
            raise ValueError('calendar_name_required')
        key=slugify(name)
        # Reuse an existing calendar with the same exact name, including
        # one created during an earlier step of this options flow.
        registry=er.async_get(self.hass)
        existing=next(
            (e for e in self.hass.config_entries.async_entries('local_calendar')
             if e.data.get('storage_key')==key),None
        )
        if existing is not None:
            if existing.data.get('calendar_name')!=name:
                raise ValueError('calendar_exists')
            for _ in range(10):
                entity_id=registry.async_get_entity_id('calendar','local_calendar',existing.entry_id)
                if entity_id:
                    return entity_id
                await asyncio.sleep(.2)
            raise ValueError('calendar_not_ready')
        result=await self.hass.config_entries.flow.async_init(
            'local_calendar',context={'source':'user'},
            data={'calendar_name':name,'import':'create_empty'},
        )
        if result.get('type')!=data_entry_flow.FlowResultType.CREATE_ENTRY:
            raise ValueError('calendar_creation_failed')
        entry=result.get('result')
        if entry is None:
            raise ValueError('calendar_creation_failed')
        registry=er.async_get(self.hass)
        for _ in range(10):
            entity_id=registry.async_get_entity_id('calendar','local_calendar',entry.entry_id)
            if entity_id:
                return entity_id
            await asyncio.sleep(.2)
        raise ValueError('calendar_not_ready')

    async def async_step_create_calendar(self,user_input=None):
        """Create a Local Calendar without requiring any group to be edited."""
        errors={}
        if user_input is not None:
            try:
                await self.create_local_calendar(user_input['calendar_name'])
            except (ValueError, KeyError) as err:
                errors['base']=str(err)
            except Exception:
                errors['base']='calendar_creation_failed'
            else:
                return await self.async_step_init()
        return self.async_show_form(
            step_id='create_calendar',
            data_schema=vol.Schema({vol.Required('calendar_name'):str}),
            errors=errors,
        )

    async def async_step_general(self,user_input=None):
        errors={}
        if user_input is not None:
            if user_input.get('indoor_auto'):
                groups=self.config_entry.options.get('groups',{})
                if not ordered(user_input):
                    errors['winter']='invalid_thresholds'
                elif any(not g.get('inherit',True) and not ordered(g) for g in groups.values()):
                    errors['base']='invalid_group_thresholds'
            else:
                import datetime
                try:
                    a=datetime.date(2001,int(user_input['winter_month']),int(user_input['winter_day']))
                    b=datetime.date(2001,int(user_input['summer_month']),int(user_input['summer_day']))
                    if a==b:raise ValueError()
                except ValueError:errors['base']='invalid_dates'
            if not errors:return self.save(**user_input)
        data={**self.config_entry.options,**(user_input or {})}
        return self.async_show_form(step_id='general',data_schema=schema(GENERAL,data),errors=errors)
    async def async_step_sources(self,user_input=None):
        calendars=('closure','holiday')
        sensors=(('outdoor','sensor'),('power','sensor'),('block','input_boolean'))
        old=self.config_entry.options
        errors={}
        if user_input is not None:
            data=dict(old)
            for k,_ in sensors:
                if k in user_input:
                    data[k]=user_input[k]
            for k in calendars:
                # The form omits an optional entity when the user clears it.
                selected=(user_input.get(k) or '').strip()
                if user_input.get('create_'+k):
                    try:
                        selected=await self.create_local_calendar(user_input.get('new_'+k+'_name',''))
                    except (ValueError,KeyError) as err:
                        errors['base']=str(err)
                    except Exception:
                        errors['base']='calendar_creation_failed'
                if selected:
                    data[k]=selected
                else:
                    data.pop(k,None)
            if not errors:
                return self.async_create_entry(title='',data=data)
            old={**data,**user_input}
        fields={}
        for k in calendars:
            flag='create_'+k
            fields[vol.Required(flag,default=old.get(flag,False))]=bool
            # A default would silently restore a cleared calendar on submit.
            hint={'suggested_value':old[k]} if old.get(k) else {}
            fields[data_entry_flow.Optional(k,description=hint,visible={'field':flag,'value':False})]=entity('calendar')
            fields[data_entry_flow.Required('new_'+k+'_name',default=old.get('new_'+k+'_name',''),visible={'field':flag,'value':True})]=str
        for k,v in sensors:
            fields[(vol.Optional(k,default=old[k]) if old.get(k) else vol.Optional(k))]=entity(v)
        return self.async_show_form(step_id='sources',data_schema=vol.Schema(fields),errors=errors)
    def group_summary(self,groups):
        lines=[]
        for name,g in sorted(groups.items()):
            units=g.get('units',[])
            lines.append(f"**{name}** — {g.get('calendar','—')} ({len(units)} Ariabox)")
            for unit in units:
                state=self.hass.states.get(unit)
                label=state.name if state else unit
                lines.append(f"- {label} (`{unit}`)" if label!=unit else f"- `{unit}`")
            lines.append("")
        return "\n".join(lines) or "Nessun gruppo creato."
    def group_selector(self,groups):
        return s.SelectSelector(s.SelectSelectorConfig(options=[s.SelectOptionDict(value=name,label=f"{name} — {g.get('calendar','—')} ({len(g.get('units',[]))} Ariabox)") for name,g in sorted(groups.items())],mode=s.SelectSelectorMode.DROPDOWN))
    async def async_step_group(self,user_input=None):
        groups=self.config_entry.options.get('groups',{})
        errors={}
        if user_input is not None:
            self.name=user_input['name'].strip()
            if not self.name:errors['name']='empty_name'
            elif any(self.name.casefold()==n.casefold() for n in groups):errors['name']='duplicate_name'
            else:return await self.async_step_members()
        return self.async_show_form(step_id='group',data_schema=vol.Schema({vol.Required('name',default=(user_input or {}).get('name','')):str}),errors=errors,description_placeholders={'groups':self.group_summary(groups)})
    async def async_step_edit_group(self,user_input=None):
        groups=self.config_entry.options.get('groups',{})
        if not groups:return self.async_abort(reason='no_groups')
        if user_input is not None and user_input['name'] in groups:
            self.name=user_input['name']
            return await self.async_step_members()
        return self.async_show_form(step_id='edit_group',data_schema=vol.Schema({vol.Required('name'):self.group_selector(groups)}),description_placeholders={'groups':self.group_summary(groups)})
    async def async_step_members(self,user_input=None):
        groups=dict(self.config_entry.options.get('groups',{}))
        old=groups.get(self.name,{})
        errors={}
        if user_input is not None:
            values={**old,**{k:v for k,v in user_input.items() if k not in ('create_calendar','new_calendar_name')}}
            # Fields hidden by Home Assistant are omitted from user_input;
            # merging old preserves their configured values when a toggle changes.
            if (self.config_entry.options.get('indoor_auto') and not values.get('inherit',True)
                    and not ordered(values)):
                errors['winter']='invalid_thresholds'
            if not errors and user_input.get('create_calendar'):
                try:
                    values['calendar']=await self.create_local_calendar(user_input.get('new_calendar_name',''))
                except (ValueError,KeyError) as err:
                    errors['base']=str(err)
                except Exception:
                    errors['base']='calendar_creation_failed'
            if not values.get('calendar'):
                errors['base']=errors.get('base','calendar_required')
            if not values.get('units'):
                errors['base']=errors.get('base','empty_group')
            elif any(set(values['units']) & set(g['units']) for n,g in groups.items() if n!=self.name):
                errors['base']=errors.get('base','duplicate_unit')
            if not errors:
                groups[self.name]=values
                return self.save(groups=groups)
        data={**old,**(user_input or {})}
        assigned=sorted({u for n,g in groups.items() if n!=self.name for u in g.get('units',[])})
        unit_selector=s.EntitySelector(s.EntitySelectorConfig(domain='climate',multiple=True,exclude_entities=assigned))
        fields={}
        conditional={'winter':('inherit',False),'summer':('inherit',False),
                     'vacation_temp':('vacation_protection',True),
                     'vacation_hysteresis':('vacation_protection',True),
                     'max_advance':('adaptive',True),
                     'fallback_advance':('adaptive',True),
                     'advance_margin':('adaptive',True)}
        specs=[('create_calendar',False,bool),
            ('calendar',old.get('calendar',''),entity('calendar')),
            ('new_calendar_name','',str),
            ('units',old.get('units',[]),unit_selector),
            ('enabled',old.get('enabled',True),bool),
            ('monitor_only',old.get('monitor_only',False),bool),
            ('inherit',old.get('inherit',True),bool),
            ('winter',old.get('winter',20),number(10,30,.5)),
            ('summer',old.get('summer',26),number(10,30,.5)),
            ('eco',old.get('eco',True),bool),
            ('adaptive',old.get('adaptive',True),bool),
            ('max_advance',old.get('max_advance',self.config_entry.options.get('max_advance',360)),number(30,720)),
            ('fallback_advance',old.get('fallback_advance',self.config_entry.options.get('fallback_advance',120)),number(0,720)),
            ('advance_margin',old.get('advance_margin',self.config_entry.options.get('advance_margin',20)),number(0,30)),
            ('priority',old.get('priority',1),number(1,100)),
            ('start_gap',old.get('start_gap',0),number(0,60)),
            ('vacation_protection',old.get('vacation_protection',False),bool),
            ('vacation_temp',old.get('vacation_temp',10),number(5,15,.5)),
            ('vacation_hysteresis',old.get('vacation_hysteresis',1),number(.5,2,.5))]
        conditional.update({'calendar':('create_calendar',False),'new_calendar_name':('create_calendar',True)})
        for k,d,selector in specs:
            value=data.get(k,d)
            visible=conditional.get(k)
            if visible:
                required= k=='new_calendar_name' or k not in ('calendar',)
                marker=(data_entry_flow.Required if required else data_entry_flow.Optional)(
                    k,default=value,visible={'field':visible[0],'value':visible[1]}
                )
            else:
                marker=vol.Required(k,default=value)
            fields[marker]=selector
        return self.async_show_form(step_id='members',data_schema=vol.Schema(fields),
                                    errors=errors,description_placeholders={'name':self.name,'groups':self.group_summary(groups)})
    async def async_step_delete_group(self,user_input=None):
        groups=dict(self.config_entry.options.get('groups',{}))
        if not groups:return self.async_abort(reason='no_groups')
        if user_input is not None:
            groups.pop(user_input['name'],None);return self.save(groups=groups)
        return self.async_show_form(step_id='delete_group',data_schema=vol.Schema({vol.Required('name'):self.group_selector(groups)}))
